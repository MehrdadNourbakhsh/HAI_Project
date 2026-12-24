// Tool B's Not explored row, shown under the agent's answer in the same style as the Explored row
// above it (ExploredSteps). Collapsed to one line, it opens to list the related places the agent
// did not explore. What it did explore is shown in both tools, so this row is the only difference
// between Tool A and Tool B. Items that have been opened are shown in a lighter colour.
// Clicking a Not explored item opens its code and, when the item has a cue,
// shows the cue under it. Clicking the open item again hides the cue.
// Only one cue is shown at a time.
import { ChevronDown, ChevronRight, CircleDashed } from 'lucide-react'
import { useState } from 'react'
import type { Panel, Range } from '@/lib/data'

const key = (r: Range) => `${r.file}:${r.start}-${r.end}`

export function ExplanationPanel({ panel, onToggle, onItem }: {
  panel: Panel
  onToggle: (open: boolean) => void
  onItem: (part: 'read' | 'not_explored', range: Range) => void
}) {
  const [shown, setShown] = useState(false)
  const [visited, setVisited] = useState<Set<string>>(new Set())
  const [expanded, setExpanded] = useState<string | null>(null)

  const open = (part: 'read' | 'not_explored', r: Range) => {
    setVisited((v) => new Set(v).add(key(r)))
    onItem(part, r)
  }

  const n = panel.not_explored.length

  return (
    <div className="min-w-0 text-[13px] text-neutral-300">
      <button type="button" onClick={() => { setShown(!shown); onToggle(!shown) }} aria-expanded={shown}
        className="row-title flex cursor-pointer items-center gap-1.5 text-[12.5px] text-neutral-400 hover:text-neutral-200">
        {shown ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
        <CircleDashed className="size-3.5" />
        Not explored by agent · {n} {n === 1 ? 'place' : 'places'}
      </button>
      {shown && (
      <section className="unexplored-box mt-2 border-l border-fg/10 pl-3">
        <ul className="divide-y divide-fg/5">
          {panel.not_explored.map((it) => {
            const seen = visited.has(key(it))
            const isOpen = expanded === key(it)
            const click = () => {
              if (it.cue && isOpen) return setExpanded(null)
              setExpanded(it.cue ? key(it) : null)
              open('not_explored', it)
            }
            return (
              <li key={key(it)}>
                <button type="button" onClick={click} aria-expanded={it.cue ? isOpen : undefined}
                  className="flex w-full min-w-0 cursor-pointer items-start gap-2 rounded px-1.5 py-1.5 text-left hover:bg-fg/5">
                  <span className={`min-w-0 flex-1 truncate font-mono text-[12px] ${seen ? 'text-sky-300/60' : 'text-sky-300'}`}
                    title={`${it.file}:${it.start}–${it.end}`}>
                    {it.file}:{it.start}–{it.end}
                  </span>
                  {it.cue && (isOpen
                    ? <ChevronDown className="mt-0.5 size-3.5 shrink-0 text-neutral-500" />
                    : <ChevronRight className="mt-0.5 size-3.5 shrink-0 text-neutral-500" />)}
                </button>
                {it.cue && isOpen && (
                  <p className="px-1.5 pb-2 text-[12px] leading-snug text-neutral-400">{it.cue}</p>
                )}
              </li>
            )
          })}
        </ul>
      </section>
      )}
    </div>
  )
}
