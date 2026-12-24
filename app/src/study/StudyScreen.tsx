// The study screen for one answer (mockups s2 and s4), laid out like Cursor:
// file tree, editor, and the chat with the agent's answer. Tool A and Tool B
// are the same screen, and Tool B only adds the explanation panel button.
import { Clock } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable'
import type { Answer, Range, RepoSnapshot } from '@/lib/data'
import { ChatPanel } from './ChatPanel'
import { CodeEditor, type Jump } from './CodeEditor'
import { FileTree } from './FileTree'
import { SearchPanel, type SearchRequest } from './SearchPanel'
import { Sidebar, type SidebarTab } from './Sidebar'
import { QuestionBar } from './QuestionBar'
import type { AnswerResult, Condition, Judgment, Log } from './types'

// Only the timer redraws every second. Redrawing the whole screen would
// restart the code blocks in the answer and make them flicker.
function Timer({ start }: { start: number }) {
  const [now, setNow] = useState(start)
  useEffect(() => {
    const t = setInterval(() => setNow(performance.now()), 1000)
    return () => clearInterval(t)
  }, [])
  const ms = Math.max(0, now - start)
  const mm = String(Math.floor(ms / 60000)).padStart(2, '0')
  const ss = String(Math.floor(ms / 1000) % 60).padStart(2, '0')
  return (
    <span className="ml-auto flex items-center gap-1.5 font-mono text-neutral-300">
      <Clock className="size-3.5" /> {mm}:{ss}
    </span>
  )
}

export function StudyScreen({ answer, repo, condition, log, onSubmit, progress }: {
  answer: Answer
  repo: RepoSnapshot
  condition: Condition
  log: Log
  onSubmit: (result: AnswerResult) => void
  progress?: { index: number; total: number }
}) {
  const files = useMemo(() => Object.keys(repo.files), [repo])
  // Where each name is defined (def or class lines in Python files), for go to definition.
  const definitions = useMemo(() => {
    const out = new Map<string, Range[]>()
    const re = /^\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)/
    for (const [file, text] of Object.entries(repo.files)) {
      if (!/\.(py|pyi|pyx)$/.test(file)) continue
      text.split('\n').forEach((l, i) => {
        const m = re.exec(l)
        if (m) out.set(m[1], [...(out.get(m[1]) ?? []), { file, start: i + 1, end: i + 1 }])
      })
    }
    return out
  }, [repo])
  const preferred = useMemo(() => new Set(answer.panel.read.map((r) => r.file)), [answer])
  const first = answer.cited_lines[0]
  // The repository's README is open until the answer appears, then the first cited file opens.
  const readme = ['README.md', 'README.rst', 'README.txt', 'README'].find((f) => f in repo.files) ?? ''
  const [openFile, setOpenFile] = useState(readme)
  const [jump, setJump] = useState<Jump | null>(null)
  const [answered, setAnswered] = useState(false)
  const [judgment, setJudgment] = useState<Judgment>(null)
  const [locations, setLocations] = useState<Range[]>([])
  const [confidence, setConfidence] = useState<number | null>(null)
  const [panelOpen, setPanelOpen] = useState(false)
  const [tab, setTab] = useState<SidebarTab>('explorer')
  const [searchRequest, setSearchRequest] = useState<SearchRequest | null>(null)
  const [focusSeq, setFocusSeq] = useState(0)
  const seq = useRef(1)
  // The time for an answer starts when the answer appears, not when the screen opens.
  const startRef = useRef(0)

  const showAnswer = () => {
    startRef.current = performance.now()
    setAnswered(true)
    if (first) {
      setOpenFile(first.file)
      setJump({ range: first, kind: 'citation', seq: seq.current++ })
    }
    log({ type: 'answer_shown', answerId: answer.id, condition })
  }

  const open = (range: Range, kind: Jump['kind']) => {
    setOpenFile(range.file)
    setJump({ range, kind, seq: seq.current++ })
    log({ type: 'file_opened', file: range.file, source: kind })
  }


  return (
    <div className="flex h-full flex-col bg-[var(--c-bg)] text-[var(--c-text)]">
      <header className="flex h-10 shrink-0 items-center gap-3 border-b border-[var(--c-line)] bg-[var(--c-bg)] px-4 text-[13px]">
        <Badge variant="secondary">Tool {condition}</Badge>
        <span className="text-neutral-400">Study</span>
        {answered ? <Timer start={startRef.current} /> : (
          <span className="ml-auto flex items-center gap-1.5 font-mono text-neutral-500">
            <Clock className="size-3.5" /> 00:00
          </span>
        )}
      </header>

      <ResizablePanelGroup orientation="horizontal" className="min-h-0 flex-1">
        <ResizablePanel defaultSize="18%" minSize="10%">
          <Sidebar tab={tab}
            onTab={(t) => { setTab(t); log({ type: 'sidebar_tab', tab: t }) }}
            onSearchShortcut={() => { setTab('search'); setFocusSeq((n) => n + 1); log({ type: 'sidebar_tab', tab: 'search' }) }}
            explorer={<FileTree repo={repo.repo} files={files} openFile={openFile} explored={answered ? preferred : undefined}
              onOpen={(f) => open({ file: f, start: 1, end: 1 }, 'tree')} />}
            search={<SearchPanel files={repo.files} request={searchRequest} focusSeq={focusSeq}
              onOpen={(r) => open(r, 'search')}
              onSearch={(s) => log({ type: 'search_run', ...s })} />} />
        </ResizablePanel>
        <ResizableHandle className="bg-[var(--c-line)]" />
        <ResizablePanel defaultSize="50%" minSize="25%">
          <CodeEditor
            file={openFile}
            content={repo.files[openFile] ?? ''}
            rendered={repo.rendered?.[openFile]}
            cited={answer.cited_lines}
            scrollMarks={panelOpen ? answer.panel.not_explored : undefined}
            jump={jump}
            marked={locations}
            canMark={judgment === 'incomplete'}
            onMark={(r) => {
              // Several places can be marked. A mark that overlaps or touches an earlier one in the same file is merged with it.
              setLocations((prev) => {
                const touching = prev.filter((m) => m.file === r.file && r.start <= m.end + 1 && m.start <= r.end + 1)
                const merged = touching.reduce((a, m) => ({ file: a.file, start: Math.min(a.start, m.start), end: Math.max(a.end, m.end) }), r)
                return [...prev.filter((m) => !touching.includes(m)), merged]
              })
              log({ type: 'missing_location_marked', ...r })
            }}
            onPreview={(f, on) => log({ type: 'preview_toggled', file: f, on })}
            onFindUsages={(word, line) => {
              // Like VS Code. A name with one definition jumps there. On the definition itself, or when the
              // name is defined in several places or nowhere, the search view lists every match, definitions first.
              const defs = definitions.get(word) ?? []
              const onDef = defs.some((d) => d.file === openFile && d.start === line)
              if (defs.length === 1 && !onDef) {
                log({ type: 'usages_requested', word, file: openFile, line, result: 'definition' })
                open(defs[0], 'definition')
                return
              }
              log({ type: 'usages_requested', word, file: openFile, line, result: 'usages' })
              setTab('search')
              setSearchRequest({ query: word, matchCase: true, wholeWord: true, seq: seq.current++ })
            }}
          />
        </ResizablePanel>
        <ResizableHandle className="bg-[var(--c-line)]" />
        <ResizablePanel defaultSize="32%" minSize="20%">
          <ChatPanel
            answer={answer}
            files={repo.files}
            preferred={preferred}
            showPanelButton={condition === 'B'}
            onSend={() => log({ type: 'question_sent', answerId: answer.id, condition })}
            onAnswered={showAnswer}
            onCite={(r) => open(r, 'citation')}
            onExploredToggle={(on) => log({ type: 'explored_toggled', open: on })}
            onExploredItem={(r) => {
              log({ type: 'explored_item_clicked', file: r.file, start: r.start, end: r.end })
              open(r, 'explored')
            }}
            onPanelToggle={(on) => {
              setPanelOpen(on)
              log({ type: on ? 'panel_opened' : 'panel_closed' })
            }}
            onTermShown={(term) => log({ type: 'term_shown', term })}
            onPanelItem={(part, r) => {
              log({ type: 'panel_item_clicked', part, file: r.file, start: r.start, end: r.end })
              open(r, 'panel')
            }}
          />
        </ResizablePanel>
      </ResizablePanelGroup>

      {/* The assessment can only be filled in once the answer is shown. */}
      <div className={answered ? undefined : 'pointer-events-none opacity-40'} aria-disabled={!answered}>
      <QuestionBar
        onDefinitionShown={() => log({ type: 'definition_shown' })}
        judgment={judgment}
        onJudgment={(j) => {
          setJudgment(j)
          log({ type: 'judgment_changed', judgment: j })
          if (j === 'complete' && locations.length) {
            setLocations([])
            log({ type: 'missing_location_cleared', all: true })
          }
        }}
        locations={locations}
        onJumpLocation={(r) => open(r, 'location')}
        progress={progress}
        onClearLocation={(r) => {
          setLocations((prev) => prev.filter((m) => m !== r))
          log({ type: 'missing_location_cleared', file: r.file, start: r.start, end: r.end })
        }}
        confidence={confidence}
        onConfidence={(v) => {
          setConfidence(v)
          log({ type: 'confidence_set', value: v })
        }}
        onSubmit={() => {
          if (!judgment || confidence === null) return
          const result: AnswerResult = {
            answerId: answer.id, condition, judgment,
            missingLocations: judgment === 'incomplete' ? locations : [],
            confidence, timeMs: Math.round(performance.now() - startRef.current),
          }
          log({ type: 'answer_submitted', result })
          onSubmit(result)
        }}
      />
      </div>
    </div>
  )
}
