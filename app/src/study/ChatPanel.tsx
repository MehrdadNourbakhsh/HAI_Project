// The chat column, styled like Cursor's agent chat. The question starts in the
// message box, and the participant sends it with Enter or the send button. The
// chat then shows it as the user's message with "Thinking" for a few seconds,
// and then the agent's final (stored) answer. Only the final answer is shown,
// not the agent's steps, because the steps would repeat what Tool B's panel
// shows. Above the answer, both tools show what the agent explored (searches and files
// read), collapsed to one line as in Cursor. After sending, the message box is turned off.
import { ArrowUp, ChevronDown, Infinity as InfinityIcon, Sparkles } from 'lucide-react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import type { Answer, Range, Term } from '@/lib/data'
import { AnswerMarkdown } from './AnswerMarkdown'
import { ExplanationPanel } from './ExplanationPanel'
import { ExploredSteps } from './ExploredSteps'

// The model that produced every answer in the study (Claude Code runs).
const MODEL_LABEL = 'Sonnet 5'
// How long "Thinking" is shown before the answer appears, the same for every answer.
const THINK_MS = 5000

type Stage = 'ready' | 'thinking' | 'answered'

// The question with its terms underlined. Hovering a term shows what it means.
function QuestionText({ text, terms, onTermShown }: { text: string; terms: Term[]; onTermShown: (term: string) => void }) {
  const marks = terms
    .map((t) => ({ t, at: t.match ? text.indexOf(t.match) : -1 }))
    .filter((m) => m.at >= 0)
    .sort((a, b) => a.at - b.at)
  const parts: ReactNode[] = []
  let pos = 0
  for (const { t, at } of marks) {
    if (at < pos) continue
    const word = text.slice(at, at + t.match!.length)
    parts.push(text.slice(pos, at))
    parts.push(
      <Tooltip key={t.term} onOpenChange={(o) => o && onTermShown(t.term)}>
        <TooltipTrigger asChild>
          <span className="cursor-help underline decoration-[var(--c-faint)] decoration-dotted underline-offset-[3px]">{word}</span>
        </TooltipTrigger>
        <TooltipContent side="top" className="max-w-72 text-[12.5px] leading-snug">
          <span className="font-semibold">{t.term}</span> {t.text}
        </TooltipContent>
      </Tooltip>,
    )
    pos = at + word.length
  }
  parts.push(text.slice(pos))
  return <>{parts}</>
}

export function ChatPanel({ answer, files, preferred, showPanelButton, onSend, onAnswered, onCite, onExploredToggle, onExploredItem,
  onPanelToggle, onPanelItem, onTermShown }: {
  answer: Answer
  files: Record<string, string>
  preferred: Set<string>
  showPanelButton: boolean
  onSend: () => void
  onAnswered: () => void
  onCite: (range: Range) => void
  onExploredToggle: (open: boolean) => void
  onExploredItem: (range: Range) => void
  onPanelToggle: (open: boolean) => void
  onPanelItem: (part: 'read' | 'not_explored', range: Range) => void
  onTermShown: (term: string) => void
}) {
  const [stage, setStage] = useState<Stage>('ready')
  const timer = useRef<number | undefined>(undefined)
  const input = useRef<HTMLDivElement>(null)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  useEffect(() => { input.current?.focus() }, [])
  const question = <QuestionText text={answer.prompt} terms={answer.terms ?? []} onTermShown={onTermShown} />

  const send = () => {
    if (stage !== 'ready') return
    setStage('thinking')
    onSend()
    timer.current = window.setTimeout(() => {
      setStage('answered')
      onAnswered()
    }, THINK_MS)
  }

  return (
    <div className="flex h-full flex-col bg-[var(--c-bg)]">
      <div className="presentation-title-wrap">
        <div className="presentation-title"><Sparkles className="size-4" /> AI Assistant</div>
      </div>
      <div className="chat-scroll thin-scroll min-h-0 flex-1 overflow-x-hidden overflow-y-auto">
        <div className="min-w-0 space-y-4 px-4 pt-4 pb-6">
          {stage !== 'ready' && (
            // User message
            <div className="rounded-lg border border-[var(--c-line-2)] bg-[var(--c-surface)] px-3 py-2.5 text-[13.5px] leading-relaxed text-[var(--c-text)]">
              {question}
            </div>
          )}

          {stage === 'thinking' && (
            <div className="thinking-text text-[13px]" role="status">Thinking</div>
          )}

          {stage === 'answered' && <ExploredSteps panel={answer.panel} onToggle={onExploredToggle} onItem={onExploredItem} />}

          {/* Agent response */}
          {stage === 'answered' && (
            <div>
            <p className="presentation-label">Agent's answer</p>
            <div className="answer-box">
              <AnswerMarkdown text={answer.answer_markdown} files={files} preferred={preferred} onCite={onCite} />
            </div>
            </div>
          )}

          {/* Tool B only, after the answer: what the agent did not explore, in the same style as Explored. */}
          {stage === 'answered' && showPanelButton && (
            <ExplanationPanel panel={answer.panel} onToggle={onPanelToggle} onItem={onPanelItem} />
          )}
        </div>
      </div>

      {/* Message box. Before sending it holds the question, afterwards it is turned off. */}
      <div className="shrink-0 px-3 pb-3">
        <div aria-disabled={stage !== 'ready'} title={stage === 'ready' ? undefined : 'Chat is turned off for this study'}
          className={`rounded-xl border bg-[var(--c-field)] ${stage === 'ready' ? 'border-[var(--c-line-3)] focus-within:border-[var(--c-line-focus)]' : 'cursor-not-allowed border-[var(--c-line-2)] select-none'}`}>
          {stage === 'ready' ? (
            <div ref={input} role="textbox" aria-readonly tabIndex={0} aria-label="Question, press Enter to send"
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  send()
                }
              }}
              className="block min-h-[4.75rem] w-full px-3 pt-2.5 pb-1 text-[13.5px] leading-relaxed whitespace-pre-wrap text-[var(--c-text)] outline-none">
              {question}
            </div>
          ) : (
            <div className="px-3 pt-2.5 pb-6 text-[13px] text-[var(--c-faint)]">Chat is turned off for this study</div>
          )}
          <div className="flex items-center gap-2 px-2 pb-2 text-[12.5px] text-[var(--c-muted)]">
            <span className="flex items-center gap-1 rounded-full bg-[var(--c-chip)] px-2.5 py-1">
              <InfinityIcon className="size-3.5" /> Agent <ChevronDown className="size-3 opacity-70" />
            </span>
            <span className="flex items-center gap-1 px-1.5 py-1">
              {MODEL_LABEL} <ChevronDown className="size-3 opacity-70" />
            </span>
            {stage === 'ready' ? (
              <button type="button" onClick={send} aria-label="Send"
                className="ml-auto flex size-7 cursor-pointer items-center justify-center rounded-full bg-[var(--c-text)] text-[var(--c-bg)] hover:bg-fg">
                <ArrowUp className="size-4" />
              </button>
            ) : (
              <span className="ml-auto flex size-7 items-center justify-center rounded-full bg-[var(--c-chip-2)] text-[var(--c-faint)]">
                <ArrowUp className="size-4" />
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
