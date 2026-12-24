// Read-only Monaco editor styled like Cursor: a tab, a breadcrumb path, and
// Cursor's colours. Cited lines are highlighted, a jump (from a citation or a
// panel item) scrolls to its lines, and "Mark as missing" takes the selected
// lines (or the line with the cursor). Markdown files can be shown as source
// or as a rendered preview, and so can .rst files (rendered by export.py).
import Editor, { type OnMount } from '@monaco-editor/react'
import { ChevronRight, Eye, FileCode, Flag } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { languageFor, type Range } from '@/lib/data'
import { FileIcon } from './FileIcon'
import { EDITOR_FONT, EDITOR_FONT_SIZE, EDITOR_THEME } from '@/lib/monaco'

type Ed = Parameters<OnMount>[0]
const NONE: Range[] = []

export type Jump = { range: Range; kind: 'citation' | 'panel' | 'explored' | 'search' | 'tree' | 'location' | 'definition'; seq: number }

export function CodeEditor({ file, content, rendered, cited, scrollMarks = NONE, jump, marked, canMark, onMark, onPreview, onFindUsages }: {
  file: string
  content: string
  rendered?: string
  cited: Range[]
  // Ranges shown only as marks in the scroll bar (Tool B's Not explored items, while the panel is open).
  scrollMarks?: Range[]
  jump: Jump | null
  marked: Range[]
  canMark: boolean
  onMark: (range: Range) => void
  onPreview: (file: string, on: boolean) => void
  // Ctrl or Cmd click on a name: show where it is defined and used (in the search view).
  onFindUsages: (word: string, line: number) => void
}) {
  const edRef = useRef<Ed | null>(null)
  const usagesRef = useRef(onFindUsages)
  usagesRef.current = onFindUsages
  const decos = useRef<string[]>([])
  const [ready, setReady] = useState(false)
  const isMarkdown = file.toLowerCase().endsWith('.md')
  const canPreview = isMarkdown || !!rendered
  const [preview, setPreview] = useState(false)
  const showPreview = canPreview && preview

  // A newly opened file always starts as source, and a jump needs the source.
  useEffect(() => setPreview(false), [file, jump])

  // Highlights: cited lines (yellow), the lines of the last panel jump (blue),
  // and the marked missing location (red).
  useEffect(() => {
    const ed = edRef.current
    if (!ed || !ready) return
    const line = (r: Range, className: string) => ({
      range: { startLineNumber: r.start, startColumn: 1, endLineNumber: r.end, endColumn: 1 },
      options: { isWholeLine: true, className, linesDecorationsClassName: `${className}-gutter` },
    })
    const list = cited.filter((c) => c.file === file).map((c) => line(c, 'cited-line'))
    if ((jump?.kind === 'panel' || jump?.kind === 'explored' || jump?.kind === 'search' || jump?.kind === 'definition') && jump.range.file === file)
      list.push(line(jump.range, 'panel-line'))
    for (const m of marked) if (m.file === file) list.push(line(m, 'marked-line'))
    // Not explored items: only a mark in the scroll bar, the code itself is not changed.
    const marks = scrollMarks.filter((m) => m.file === file).map((m) => ({
      range: { startLineNumber: m.start, startColumn: 1, endLineNumber: m.end, endColumn: 1 },
      options: { isWholeLine: true, overviewRuler: { color: '#aaa0fa', position: 7 /* full width */ } },
    }))
    decos.current = ed.deltaDecorations(decos.current, [...list, ...marks])
  }, [file, cited, scrollMarks, jump, marked, ready, content, showPreview])

  // Scroll to a jump target, or to the top when a file is opened from the tree.
  useEffect(() => {
    const ed = edRef.current
    if (!ed || !ready || showPreview) return
    if (jump && jump.range.file === file && jump.kind !== 'tree') {
      ed.revealLinesInCenter(jump.range.start, jump.range.end)
      ed.setSelection({ startLineNumber: jump.range.start, startColumn: 1, endLineNumber: jump.range.start, endColumn: 1 })
    } else {
      ed.setScrollTop(0)
    }
  }, [jump, file, ready, showPreview])

  const mark = () => {
    const sel = edRef.current?.getSelection()
    if (!sel) return
    let end = sel.endLineNumber
    // A selection that ends at the very start of a line does not include that line.
    if (end > sel.startLineNumber && sel.endColumn === 1) end -= 1
    onMark({ file, start: sel.startLineNumber, end })
  }

  const parts = file ? file.split('/') : []
  const markHint = !canMark ? 'Tick "Incomplete" first'
    : showPreview ? 'Switch to Source to mark lines'
      : 'Marks the selected lines, or the line with the cursor'

  return (
    <div className="flex h-full flex-col bg-[var(--c-bg)]">
      {/* Tab bar */}
      <div className="flex h-9 shrink-0 items-stretch justify-between border-b border-[var(--c-line)] bg-[var(--c-bg)]">
        <div className="flex items-center gap-2 border-t border-t-[var(--c-text)] border-r border-r-[var(--c-line)] bg-[var(--c-bg)] px-3 text-[13px] text-[var(--c-text)]">
          {file && <FileIcon path={file} />}
          {parts.at(-1) ?? 'No file open'}
        </div>
        <div className="flex items-center gap-1.5 pr-2">
          {canPreview && (
            <Button size="xs" variant="ghost" onClick={() => { setPreview(!preview); onPreview(file, !preview) }}>
              {preview ? <><FileCode /> Source</> : <><Eye /> Preview</>}
            </Button>
          )}
          <Tooltip>
            <TooltipTrigger asChild>
              <span>
                <Button size="xs" variant="secondary" disabled={!canMark || !file || showPreview} onClick={mark}>
                  <Flag /> Mark as missing
                </Button>
              </span>
            </TooltipTrigger>
            <TooltipContent>{markHint}</TooltipContent>
          </Tooltip>
        </div>
      </div>

      {/* Breadcrumb path, as in Cursor */}
      <div className="flex h-6 shrink-0 items-center gap-0.5 overflow-hidden px-3 text-[12px] text-[var(--c-muted-3)]">
        {parts.map((p, i) => (
          <span key={i} className="flex items-center gap-0.5 whitespace-nowrap">
            {i > 0 && <ChevronRight className="size-3 opacity-60" />}
            <span className={i === parts.length - 1 ? 'text-[var(--c-text-2)]' : ''}>{p}</span>
          </span>
        ))}
      </div>

      <div className="relative min-h-0 flex-1">
        <div className={showPreview ? 'invisible absolute inset-0' : 'absolute inset-0'}>
          <Editor
            theme={EDITOR_THEME}
            path={file}
            language={languageFor(file)}
            value={content}
            onMount={(ed) => {
              edRef.current = ed
              ed.onMouseDown((e) => {
                if (!(e.event.ctrlKey || e.event.metaKey) || !e.target.position) return
                const word = ed.getModel()?.getWordAtPosition(e.target.position)
                if (word) usagesRef.current(word.word, e.target.position.lineNumber)
              })
              setReady(true)
            }}
            options={{
              readOnly: true,
              domReadOnly: true,
              minimap: { enabled: false },
              fontFamily: EDITOR_FONT,
              fontSize: EDITOR_FONT_SIZE,
              padding: { top: 6 },
              lineDecorationsWidth: 16,
              lineNumbersMinChars: 4,
              scrollBeyondLastLine: false,
              automaticLayout: true,
              renderLineHighlight: 'none',
              contextmenu: false,
              guides: { indentation: true },
              stickyScroll: { enabled: false },
              scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10 },
            }}
          />
        </div>
        {showPreview && (
          <ScrollArea className="absolute inset-0">
            {isMarkdown ? (
              <div className="md-preview mx-auto max-w-3xl px-8 py-6">
                <Markdown remarkPlugins={[remarkGfm]}>{content}</Markdown>
              </div>
            ) : (
              // HTML made by docutils from the pinned repository, with raw HTML turned off.
              <div className="md-preview rst-preview mx-auto max-w-3xl px-8 py-6"
                dangerouslySetInnerHTML={{ __html: rendered ?? '' }} />
            )}
          </ScrollArea>
        )}
      </div>
    </div>
  )
}
