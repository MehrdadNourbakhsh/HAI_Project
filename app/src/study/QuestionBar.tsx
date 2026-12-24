// Bottom panel, styled like the panel area in Cursor (where the terminal
// lives). Four numbered steps: complete or incomplete, the missing locations
// (optional, one or more), confidence from 1 to 7, and Submit.
import { Check, FileCode, Info, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import type { Range } from '@/lib/data'
import type { Judgment } from './types'

function Step({ n, done, children }: { n: number; done: boolean; children: React.ReactNode }) {
  return (
    <span className="mb-2 flex items-center gap-2 text-[12px] whitespace-nowrap text-[var(--c-muted-2)]">
      <span className={`flex size-4.5 items-center justify-center rounded-full text-[10px] font-semibold ${
        done ? 'bg-sky-500 text-white' : 'border border-[var(--c-line-5)] text-[var(--c-muted-2)]'}`}>
        {done ? <Check className="size-3" strokeWidth={3} /> : n}
      </span>
      {children}
    </span>
  )
}

// What counts as complete, shown when the participant hovers over the first question.
const COMPLETE_MEANS = 'An answer is complete if it covers everything the question asks about: every case the question is about, ' +
  'and what happens in each. It is incomplete if it leaves out something that would change what you do with the answer, ' +
  'even if everything it does say is correct.'

const selected = 'data-[state=on]:border-sky-400 data-[state=on]:bg-sky-500 data-[state=on]:font-semibold data-[state=on]:text-white data-[state=on]:hover:bg-sky-500'

export function QuestionBar({ onDefinitionShown, judgment, onJudgment, locations, onJumpLocation, onClearLocation, confidence, onConfidence,
  onSubmit, progress }: {
  judgment: Judgment
  onJudgment: (j: Exclude<Judgment, null>) => void
  locations: Range[]
  onJumpLocation: (r: Range) => void
  onClearLocation: (r: Range) => void
  confidence: number | null
  onConfidence: (v: number) => void
  onSubmit: () => void
  progress?: { index: number; total: number }
  onDefinitionShown: () => void
}) {
  const incomplete = judgment === 'incomplete'
  const missing = judgment === null ? 'Choose Complete or Incomplete'
    : confidence === null ? 'Rate your confidence' : ''
  const lines = (r: Range) => (r.start === r.end ? `${r.start}` : `${r.start}–${r.end}`)

  return (
    <div className="relative z-10 shrink-0 border-t border-[var(--c-line-4)] bg-[var(--c-surface)] text-[13px] text-[var(--c-text)] shadow-[0_-10px_24px_rgba(0,0,0,0.55)]">
      {/* Panel tab strip */}
      <div className="flex h-8 items-stretch justify-between border-b border-[var(--c-line-2)] px-4">
        <span className="flex items-center border-b-2 border-sky-400 text-[11px] font-semibold tracking-wider text-[var(--c-text-strong)] uppercase">
          Your assessment
        </span>
        {progress && (
          <span className="flex items-center text-[12px] text-[var(--c-muted-3)]">
            Answer {progress.index} of {progress.total}
          </span>
        )}
      </div>

      <div className="flex items-start gap-8 px-5 pt-3 pb-4">
        <div>
          <Step n={1} done={judgment !== null}>
            <Tooltip onOpenChange={(o) => o && onDefinitionShown()}>
              <TooltipTrigger asChild>
                <span className="flex cursor-help items-center gap-1 underline decoration-dotted underline-offset-2">
                  Is this answer complete? <Info className="size-3.5" />
                </span>
              </TooltipTrigger>
              <TooltipContent side="top" className="max-w-80 text-[12.5px] leading-snug">{COMPLETE_MEANS}</TooltipContent>
            </Tooltip>
          </Step>
          <ToggleGroup type="single" variant="outline" size="sm" spacing={0}
            value={judgment ?? ''} onValueChange={(v) => v && onJudgment(v as Exclude<Judgment, null>)}>
            <ToggleGroupItem value="complete" className={`w-28 ${selected}`}>Complete</ToggleGroupItem>
            <ToggleGroupItem value="incomplete" className={`w-28 ${selected}`}>Incomplete</ToggleGroupItem>
          </ToggleGroup>
        </div>

        <div className={`min-w-0 max-w-80 flex-1 ${incomplete ? '' : 'opacity-40'}`}>
          <Step n={2} done={locations.length > 0}>
            Where in the code is the missing part? <span className="text-[var(--c-faint-2)]">(optional)</span>
          </Step>
          <div className="thin-scroll flex h-8 w-full min-w-0 items-center gap-1.5 overflow-x-auto">
            {locations.length ? locations.map((r) => (
              <span key={`${r.file}:${r.start}`} title={`${r.file} ${lines(r)}`}
                className="flex shrink-0 items-center gap-1.5 rounded-full border border-red-400/50 bg-red-400/10 py-1 pr-1.5 pl-2.5 font-mono text-[12px] text-red-200">
                <button type="button" onClick={() => onJumpLocation(r)} title="Show the marked lines"
                  className="flex min-w-0 cursor-pointer items-center gap-1.5 hover:underline">
                  <FileCode className="size-3.5 shrink-0" />
                  <span>{r.file.split('/').pop()} {lines(r)}</span>
                </button>
                <button type="button" aria-label="Remove this mark" onClick={() => onClearLocation(r)}
                  className="cursor-pointer rounded-full p-0.5 text-red-200/70 hover:bg-fg/10 hover:text-white">
                  <X className="size-3.5" />
                </button>
              </span>
            )) : (
              <span className="truncate text-[12px] whitespace-nowrap text-[var(--c-muted-3)]">
                {incomplete ? 'Select lines, then click "Mark as missing" (one or more)' : 'Available after choosing Incomplete'}
              </span>
            )}
          </div>
        </div>

        <div>
          <Step n={3} done={confidence !== null}>How confident are you that the answer is complete?</Step>
          <div className="flex h-8 items-center gap-2">
            <span className="text-[12px] whitespace-nowrap text-[var(--c-muted-3)]">Not at all</span>
            <ToggleGroup type="single" variant="outline" size="sm" spacing={1}
              value={confidence ? String(confidence) : ''}
              onValueChange={(v) => v && onConfidence(Number(v))}>
              {[1, 2, 3, 4, 5, 6, 7].map((n) => (
                <ToggleGroupItem key={n} value={String(n)} className={`w-8 ${selected}`}>{n}</ToggleGroupItem>
              ))}
            </ToggleGroup>
            <span className="text-[12px] whitespace-nowrap text-[var(--c-muted-3)]">Very confident</span>
          </div>
        </div>

        <div className="ml-auto flex shrink-0 flex-col items-end">
          <Step n={4} done={false}>Submit your assessment</Step>
          <div className="flex h-8 items-center gap-3">
            {/* Fixed width, so the hint changing length never moves the other steps. */}
            <span className="w-48 text-right text-[12px] whitespace-nowrap text-[var(--c-muted-3)]">{missing}</span>
            <Button disabled={!!missing} onClick={onSubmit} className="w-24">Submit</Button>
          </div>
        </div>
      </div>
    </div>
  )
}
