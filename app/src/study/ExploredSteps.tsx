// What the agent explored, shown in the chat above the answer in both tools, like Cursor's
// "Explored" summary. Collapsed to one line, it opens to list the searches and the files read
// with their line ranges. A range opens the code at those lines and gets a tick once opened.
import { Check, ChevronDown, ChevronRight, FileSearch } from 'lucide-react'
import { useState } from 'react'
import type { Panel, Range } from '@/lib/data'

function toRange(file: string, lines: string): Range {
  const [a, b] = lines.split('-').map(Number)
  return { file, start: a, end: b || a }
}

export function ExploredSteps({ panel, onToggle, onItem }: {
  panel: Panel
  onToggle: (open: boolean) => void
  onItem: (range: Range) => void
}) {
  const [open, setOpen] = useState(false)
  const [visited, setVisited] = useState<Set<string>>(new Set())
  const nSearch = panel.searched_for.length
  const nRead = panel.read.length
  const summary = `Explored ${nRead} ${nRead === 1 ? 'file' : 'files'}, ${nSearch} ${nSearch === 1 ? 'search' : 'searches'}`

  return (
    <div className="text-[13px]">
      <button type="button" onClick={() => { setOpen(!open); onToggle(!open) }} aria-expanded={open}
        className="row-title flex cursor-pointer items-center gap-1.5 text-[12.5px] text-neutral-400 hover:text-neutral-200">
        {open ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
        <FileSearch className="size-3.5" />
        {summary}
      </button>
      {open && (
        <div className="explored-box mt-2 space-y-3 border-l border-fg/10 pl-3">
          <div>
            <p className="mb-1.5 text-[12px] font-medium text-neutral-400">Searched for</p>
            {nSearch ? (
              <div className="flex flex-wrap gap-1.5">
                {panel.searched_for.map((p) => (
                  <code key={p} className="rounded bg-fg/5 px-1.5 py-0.5 font-mono text-[12px] break-all text-neutral-300">{p}</code>
                ))}
              </div>
            ) : <p className="text-[12px] text-neutral-500">No searches</p>}
          </div>
          <div>
            <p className="mb-1.5 text-[12px] font-medium text-neutral-400">Read</p>
            {nRead ? (
              <ul className="space-y-1">
                {panel.read.map((r) => (
                  <li key={r.file} className="leading-snug break-all">
                    <span className="font-mono text-[12px] text-neutral-200">{r.file}</span>{' '}
                    <span className="text-[12px] text-neutral-500">lines </span>
                    {r.lines.map((l, i) => {
                      const range = toRange(r.file, l)
                      const key = `${r.file}:${l}`
                      const seen = visited.has(key)
                      return (
                        <span key={l}>
                          {i > 0 && <span className="text-neutral-600">, </span>}
                          <button type="button" onClick={() => { setVisited((v) => new Set(v).add(key)); onItem(range) }}
                            className={`cursor-pointer font-mono text-[12px] hover:underline ${seen ? 'text-sky-300/50' : 'text-sky-300'}`}>
                            {l}
                          </button>
                          {seen && i === r.lines.length - 1 && <Check className="ml-1 inline size-3 text-neutral-500" aria-label="Opened" />}
                        </span>
                      )
                    })}
                  </li>
                ))}
              </ul>
            ) : <p className="text-[12px] text-neutral-500">No files read</p>}
          </div>
        </div>
      )}
    </div>
  )
}
