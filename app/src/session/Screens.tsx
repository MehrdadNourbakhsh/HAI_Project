// The screens around the answers (mockups s1, s5, s6 and s7), in the same dark style as the study screen.
import { useEffect, useState, type ReactNode } from 'react'
import { Checkbox } from '@/components/ui/checkbox'
import type { Scenario } from '@/lib/data'
import { studyLog } from '@/lib/studyLog'

function Card({ children, wide }: { children: ReactNode; wide?: boolean }) {
  return (
    <div className="flex h-full items-center justify-center bg-[var(--c-bg)] p-6 text-[var(--c-text)]">
      <div className={`w-full ${wide ? 'max-w-3xl' : 'max-w-xl'} rounded-2xl border border-[var(--c-line-2)] bg-[var(--c-surface)] p-8 shadow-xl`}>
        {children}
      </div>
    </div>
  )
}

function MainButton({ children, disabled, onClick }: { children: ReactNode; disabled?: boolean; onClick: () => void }) {
  return (
    <div className="mt-6 flex justify-center">
      <button type="button" disabled={disabled} onClick={onClick}
        className="cursor-pointer rounded-lg bg-[var(--c-text)] px-8 py-2.5 text-[14px] font-semibold text-[var(--c-bg)] hover:bg-fg disabled:cursor-not-allowed disabled:opacity-40">
        {children}
      </button>
    </div>
  )
}

export function ConsentScreen({ onStart }: { onStart: () => void }) {
  const [agree, setAgree] = useState(false)
  return (
    <Card wide>
      <p className="text-[15px] leading-relaxed">
        In this study, you will read answers that an AI coding agent wrote about two Python projects. For each
        answer, you will decide whether it is complete and how confident you are.
      </p>
      <ul className="mt-4 list-disc space-y-2 pl-6 text-[15px]">
        <li>The session takes about 45 minutes.</li>
        <li>This page logs your clicks and timing.</li>
        <li>You can stop at any time.</li>
        <li>Your data is stored without your name and used only for this research.</li>
      </ul>
      <label className="mt-6 flex cursor-pointer items-center gap-3 rounded-lg border border-[var(--c-line-2)] bg-[var(--c-bg)] px-4 py-3 text-[15px]">
        <Checkbox checked={agree} onCheckedChange={(v) => setAgree(v === true)} />
        I have read the information above and I agree to take part in this study.
      </label>
      <MainButton disabled={!agree} onClick={onStart}>Start</MainButton>
    </Card>
  )
}

export function ReadyScreen({ part, tool, intro, scenario, onStart }: {
  part: number; tool: string; intro?: string; scenario?: Scenario | null; onStart: () => void
}) {
  return (
    <Card wide={!!scenario}>
      <h1 className="text-center text-[20px] font-semibold">Part {part} of 2 · Tool {tool}</h1>
      {intro && (
        <div className="mt-5 rounded-lg border border-[var(--c-line-2)] px-4 py-3">
          <p className="text-[12px] font-semibold tracking-wide text-[var(--c-faint)] uppercase">About this project</p>
          <p className="mt-1.5 text-[14.5px] leading-relaxed">{intro}</p>
        </div>
      )}
      {scenario && (
        <div className="mt-3 rounded-lg border border-[var(--c-line-2)] px-4 py-3">
          <p className="text-[12px] font-semibold tracking-wide text-[var(--c-faint)] uppercase">Your situation</p>
          <p className="mt-1.5 text-[14.5px] leading-relaxed">{part === 1 ? scenario.first : scenario.next}</p>
          <p className="mt-2 text-[14.5px] leading-relaxed">{scenario.lead}</p>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-[14.5px] leading-relaxed">
            {scenario.items.map((it) => <li key={it}>{it}</li>)}
          </ul>
        </div>
      )}
      <p className="mt-4 text-center text-[15px] text-neutral-400">Click Start when you are ready.</p>
      <MainButton onClick={onStart}>Start</MainButton>
    </Card>
  )
}

export function SwitchScreen({ onContinue }: { onContinue: () => void }) {
  return (
    <Card>
      <h1 className="text-center text-[20px] font-semibold">Part 1 of 2 is done</h1>
      <p className="mt-3 text-center text-[15px] text-neutral-400">Next, you will use a different tool on a different project.</p>
      <MainButton onClick={onContinue}>Continue</MainButton>
    </Card>
  )
}

const TLX = [
  { key: 'mental', name: 'Mental demand', q: 'How mentally demanding was it?', low: 'Very low', high: 'Very high' },
  { key: 'physical', name: 'Physical demand', q: 'How physically demanding was it?', low: 'Very low', high: 'Very high' },
  { key: 'temporal', name: 'Time pressure', q: 'How rushed was the pace?', low: 'Very low', high: 'Very high' },
  { key: 'performance', name: 'Performance', q: 'How successful were you?', low: 'Perfect', high: 'Failure' },
  { key: 'effort', name: 'Effort', q: 'How hard did you have to work?', low: 'Very low', high: 'Very high' },
  { key: 'frustration', name: 'Frustration', q: 'How stressed or annoyed were you?', low: 'Very low', high: 'Very high' },
] as const

export type TlxRatings = Record<(typeof TLX)[number]['key'], number>

// Raw NASA-TLX, 0 to 100 in steps of 5 (21 marks). A scale has no value until it is clicked,
// so no rating is suggested by a default position, and Continue needs all six.
export function TlxScreen({ onSubmit }: { onSubmit: (r: TlxRatings) => void }) {
  const [values, setValues] = useState<Partial<TlxRatings>>({})
  const done = TLX.every((s) => values[s.key] !== undefined)
  return (
    <Card wide>
      <p className="mb-5 text-[15px] text-neutral-400">Rate the tool you just used.</p>
      <div className="space-y-5">
        {TLX.map((s) => {
          const v = values[s.key]
          return (
            <div key={s.key} className="grid grid-cols-[13rem_1fr] items-center gap-6">
              <div>
                <p className="text-[15px] font-semibold">{s.name}</p>
                <p className="text-[13.5px] text-neutral-400">{s.q}</p>
              </div>
              <div>
                <div className="relative h-5">
                  <div className="pointer-events-none absolute inset-x-0 top-1/2 flex justify-between">
                    {Array.from({ length: 21 }, (_, i) => <span key={i} className="h-2.5 w-px -translate-y-1/2 bg-neutral-600" />)}
                  </div>
                  <input type="range" min={0} max={100} step={5} value={v ?? 50} aria-label={s.name}
                    onChange={(e) => setValues((old) => ({ ...old, [s.key]: Number(e.target.value) }))}
                    onPointerDown={(e) => {
                      const el = e.currentTarget
                      if (v === undefined) setValues((old) => ({ ...old, [s.key]: Number(el.value) }))
                    }}
                    className={`tlx-range absolute inset-0 w-full ${v === undefined ? 'unset' : ''}`} />
                </div>
                <div className="mt-1 flex justify-between text-[12.5px] text-neutral-500">
                  <span>{s.low}</span><span>{s.high}</span>
                </div>
              </div>
            </div>
          )
        })}
      </div>
      <MainButton disabled={!done} onClick={() => onSubmit(values as TlxRatings)}>Continue</MainButton>
    </Card>
  )
}

// The last question, after the second NASA-TLX. Optional, so it can be left empty.
export function FeedbackScreen({ onSubmit }: { onSubmit: (text: string) => void }) {
  const [text, setText] = useState('')
  return (
    <Card wide>
      <label htmlFor="feedback" className="text-[15px] font-semibold">
        Is there anything else you would like to tell us? <span className="font-normal text-neutral-400">(optional)</span>
      </label>
      <p className="mt-1 text-[13.5px] text-neutral-400">For example about the tools, the answers, or the study.</p>
      <textarea id="feedback" value={text} onChange={(e) => setText(e.target.value)} rows={6}
        className="mt-4 block w-full resize-y rounded-lg border border-[var(--c-line-3)] bg-[var(--c-bg)] px-3 py-2.5 text-[14px] leading-relaxed text-[var(--c-text)] outline-none focus:border-[var(--c-line-focus)]" />
      <MainButton onClick={() => onSubmit(text.trim())}>Finish</MainButton>
    </Card>
  )
}

export function ThanksScreen() {
  // The session ends here. The log is closed and downloaded once (StrictMode runs effects twice in development).
  useEffect(() => {
    if (!studyLog.isFinished()) {
      studyLog.finish()
      studyLog.download()
    }
  }, [])
  return (
    <Card>
      <h1 className="text-center text-[20px] font-semibold">Thank you</h1>
      <p className="mt-6 text-center text-[13px] text-neutral-500">
        A file with your session log was downloaded. If the researcher asks for it again,{' '}
        <button type="button" className="cursor-pointer text-sky-300 hover:underline" onClick={() => studyLog.download()}>
          download it here
        </button>.
      </p>
    </Card>
  )
}
