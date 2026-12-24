// Search across the whole project, like the search view in VS Code and Cursor. Plain text
// matches, with Match case and Whole word options. Results are grouped by file and a result
// opens the code at that line. A search started from the editor (Ctrl or Cmd click on a name)
// looks for that exact name and lists the places where it is defined first.
import { CaseSensitive, ChevronDown, ChevronRight, WholeWord } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Range } from '@/lib/data'
import { FileIcon } from './FileIcon'

const MAX_RESULTS = 1000

export type SearchRequest = { query: string; matchCase: boolean; wholeWord: boolean; seq: number }
export type SearchSummary = { query: string; matchCase: boolean; wholeWord: boolean; results: number; files: number; fromEditor: boolean }
type Hit = { file: string; line: number; text: string; definition: boolean }

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

function snippet(text: string, re: RegExp) {
  const trimmed = text.trimStart()
  const m = new RegExp(re.source, re.flags.replace('g', '')).exec(trimmed)
  const at = m ? m.index : 0
  const from = Math.max(0, at - 40)
  const shown = (from > 0 ? '…' : '') + trimmed.slice(from, from + 160)
  const parts: React.ReactNode[] = []
  let last = 0
  for (const mm of shown.matchAll(new RegExp(re.source, re.flags.includes('g') ? re.flags : re.flags + 'g'))) {
    parts.push(shown.slice(last, mm.index), <mark key={mm.index} className="rounded-sm bg-amber-400/35 text-inherit">{mm[0]}</mark>)
    last = mm.index! + mm[0].length
  }
  parts.push(shown.slice(last))
  return parts
}

export function SearchPanel({ files, request, focusSeq, onOpen, onSearch }: {
  files: Record<string, string>
  request: SearchRequest | null
  focusSeq: number
  onOpen: (range: Range) => void
  onSearch: (s: SearchSummary) => void
}) {
  const [query, setQuery] = useState('')
  const [matchCase, setMatchCase] = useState(false)
  const [wholeWord, setWholeWord] = useState(false)
  const [fromEditor, setFromEditor] = useState(false)
  const [debounced, setDebounced] = useState('')
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const input = useRef<HTMLInputElement>(null)
  const lines = useMemo(() => Object.entries(files).map(([f, t]) => [f, t.split('\n')] as const), [files])

  useEffect(() => {
    if (!request) return
    setQuery(request.query); setDebounced(request.query)
    setMatchCase(request.matchCase); setWholeWord(request.wholeWord); setFromEditor(true); setCollapsed(new Set())
  }, [request])
  useEffect(() => { if (focusSeq) input.current?.focus() }, [focusSeq])
  useEffect(() => {
    const t = setTimeout(() => setDebounced(query), 250)
    return () => clearTimeout(t)
  }, [query])

  const re = useMemo(() => {
    if (!debounced.trim()) return null
    const body = wholeWord ? `\\b${escape(debounced)}\\b` : escape(debounced)
    return new RegExp(body, matchCase ? 'g' : 'gi')
  }, [debounced, matchCase, wholeWord])

  const { hits, capped } = useMemo(() => {
    const out: Hit[] = []
    if (!re) return { hits: out, capped: false }
    const test = new RegExp(re.source, re.flags.replace('g', ''))
    const def = wholeWord ? new RegExp(`^\\s*(async\\s+)?(def|class)\\s+${escape(debounced)}\\b`, matchCase ? '' : 'i') : null
    for (const [file, ls] of lines) {
      for (let i = 0; i < ls.length; i++) {
        if (test.test(ls[i])) {
          out.push({ file, line: i + 1, text: ls[i], definition: !!def && def.test(ls[i]) })
          if (out.length >= MAX_RESULTS) return { hits: out, capped: true }
        }
      }
    }
    return { hits: out, capped: false }
  }, [re, lines, wholeWord, matchCase, debounced])

  const groups = useMemo(() => {
    const m = new Map<string, Hit[]>()
    for (const h of hits) m.set(h.file, [...(m.get(h.file) ?? []), h])
    return [...m.entries()]
  }, [hits])
  const definitions = hits.filter((h) => h.definition)

  // One log entry per search, once the participant stops typing.
  useEffect(() => {
    if (!re) return
    const t = setTimeout(() => onSearch({ query: debounced, matchCase, wholeWord, results: hits.length, files: groups.length, fromEditor }), 800)
    return () => clearTimeout(t)
  }, [re, hits.length, groups.length]) // eslint-disable-line react-hooks/exhaustive-deps

  const open = (h: Hit) => onOpen({ file: h.file, start: h.line, end: h.line })
  const toggle = (f: string) => setCollapsed((c) => { const n = new Set(c); if (n.has(f)) n.delete(f); else n.add(f); return n })
  const option = (on: boolean) => `flex size-6 cursor-pointer items-center justify-center rounded ${on ? 'bg-sky-500/25 text-sky-300' : 'text-neutral-500 hover:bg-fg/10'}`

  const row = (h: Hit, withFile: boolean) => (
    <button key={`${h.file}:${h.line}:${withFile}`} type="button" onClick={() => open(h)}
      className="flex w-full min-w-0 items-baseline gap-2 py-0.5 pr-2 pl-7 text-left hover:bg-fg/5">
      <span className="w-8 shrink-0 text-right font-mono text-[11px] text-neutral-500">{h.line}</span>
      <span className="min-w-0 truncate font-mono text-[12px]">
        {withFile && <span className="mr-1.5 text-neutral-500">{h.file.split('/').at(-1)}</span>}
        {re && snippet(h.text, re)}
      </span>
    </button>
  )

  return (
    <div className="flex h-full flex-col bg-[var(--c-bg)] text-[13px] text-[var(--c-text-2)]">
      <div className="px-3 pt-2 pb-2">
        <div className="flex items-center gap-1 rounded border border-[var(--c-line-3)] bg-[var(--c-field)] pr-1 focus-within:border-sky-500/70">
          <input ref={input} value={query} placeholder="Search" aria-label="Search the project"
            onChange={(e) => { setQuery(e.target.value); setFromEditor(false) }}
            className="min-w-0 flex-1 bg-transparent px-2 py-1 text-[13px] text-[var(--c-text)] outline-none placeholder:text-neutral-500" />
          <button type="button" title="Match case" aria-pressed={matchCase} className={option(matchCase)}
            onClick={() => { setMatchCase(!matchCase); setFromEditor(false) }}><CaseSensitive className="size-4" /></button>
          <button type="button" title="Match whole word" aria-pressed={wholeWord} className={option(wholeWord)}
            onClick={() => { setWholeWord(!wholeWord); setFromEditor(false) }}><WholeWord className="size-4" /></button>
        </div>
        <p className="mt-1.5 text-[11.5px] text-neutral-500">
          {re ? `${hits.length}${capped ? '+' : ''} ${hits.length === 1 ? 'result' : 'results'} in ${groups.length} ${groups.length === 1 ? 'file' : 'files'}`
            : 'Tip: Ctrl+click (⌘+click on a Mac) a name in the editor to see where it is defined and used.'}
        </p>
      </div>
      <div className="thin-scroll min-h-0 flex-1 overflow-y-auto pb-4">
        {definitions.length > 0 && (
          <div className="mb-2">
            <p className="px-3 py-0.5 text-[11px] font-semibold tracking-wider text-neutral-500 uppercase">Defined in</p>
            {definitions.map((h) => row(h, true))}
            <p className="mt-2 px-3 py-0.5 text-[11px] font-semibold tracking-wider text-neutral-500 uppercase">All places</p>
          </div>
        )}
        {groups.map(([file, hs]) => {
          const isOpen = !collapsed.has(file)
          return (
            <div key={file}>
              <button type="button" onClick={() => toggle(file)} title={file}
                className="flex w-full min-w-0 items-center gap-1 py-0.5 pr-2 pl-2 text-left hover:bg-fg/5">
                {isOpen ? <ChevronDown className="size-3.5 shrink-0" /> : <ChevronRight className="size-3.5 shrink-0" />}
                <FileIcon path={file} />
                <span className="truncate">{file.split('/').at(-1)}</span>
                <span className="truncate text-[11.5px] text-neutral-500">{file.split('/').slice(0, -1).join('/')}</span>
                <span className="ml-auto shrink-0 rounded-full bg-fg/10 px-1.5 text-[11px] text-neutral-400">{hs.length}</span>
              </button>
              {isOpen && hs.map((h) => row(h, false))}
            </div>
          )
        })}
        {capped && <p className="px-3 pt-2 text-[11.5px] text-neutral-500">Only the first {MAX_RESULTS} results are shown. Try a longer search.</p>}
      </div>
    </div>
  )
}
