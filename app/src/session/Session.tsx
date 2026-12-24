// The whole study session (Step 2.4). Consent, then two blocks. Each block is a ready screen,
// six answers with one tool on one project, and the NASA-TLX. A switch screen sits between the
// blocks, then an optional open question, and the thank-you screen comes last. The participant ID in the address (?pid=P03)
// decides the order (lib/order.ts). Where the participant is, is saved with the log,
// so a reload continues at the same screen (an answer restarts from the beginning).
import { useCallback, useEffect, useMemo, useState } from 'react'
import { type Answer, type RepoSnapshot, type Scenario, loadAnswer, loadIndex, loadRepo } from '@/lib/data'
import { ensureMonaco } from '@/lib/monaco'
import { type Block, orderIndex, sessionPlan } from '@/lib/order'
import { type Flow, studyLog } from '@/lib/studyLog'
import { StudyScreen } from '@/study/StudyScreen'
import type { LogEvent } from '@/study/types'
import { ConsentScreen, FeedbackScreen, ReadyScreen, SwitchScreen, ThanksScreen, TlxScreen } from './Screens'

const START: Flow = { step: 'consent', block: 0, index: 0 }

export function Session() {
  const pid = studyLog.session().participant
  const [index, setIndex] = useState<Record<string, string[]> | null>(null)
  const [flow, setFlowState] = useState<Flow>(studyLog.flow() ?? START)
  const [data, setData] = useState<{ answer: Answer; repo: RepoSnapshot } | null>(null)
  const [error, setError] = useState('')
  const [intro, setIntro] = useState<Record<string, { intro: string; scenario: Scenario | null }>>({})

  useEffect(() => { loadIndex().then(setIndex).catch((e) => setError(String(e))) }, [])
  const plan: Block[] | null = useMemo(() => (index ? sessionPlan(pid, index) : null), [index, pid])

  const go = (next: Flow) => {
    studyLog.setFlow(next)
    setFlowState(next)
  }
  const block = plan?.[flow.block]
  const answerId = flow.step === 'answer' ? block?.answers[flow.index] : undefined

  // The ready screen shows the project's intro. Loading the snapshot here also starts the download early.
  const readyRepo = flow.step === 'ready' ? block?.repo : undefined
  useEffect(() => {
    if (!readyRepo) return
    loadRepo(readyRepo)
      .then((r) => setIntro((m) => ({ ...m, [readyRepo]: { intro: r.intro ?? '', scenario: r.scenario ?? null } })))
      .catch((e) => setError(String(e)))
  }, [readyRepo])

  useEffect(() => {
    if (!answerId) return
    setData(null)
    loadAnswer(answerId)
      .then(async (answer) => {
        const [repo] = await Promise.all([loadRepo(answer.repo), ensureMonaco()])
        setData({ answer, repo })
      })
      .catch((e) => setError(String(e)))
  }, [answerId])

  const log = useCallback((e: LogEvent) => studyLog.add(e, { answerId, condition: block?.condition }),
    [answerId, block?.condition])

  if (error) return <p className="p-6 text-red-400">{error}</p>
  if (!plan || !block) return <p className="p-6 text-neutral-400">Loading…</p>

  const startBlock = () => {
    studyLog.add({ type: 'block_started', block: flow.block + 1, condition: block.condition, repo: block.repo,
                   order: orderIndex(pid), answers: block.answers })
    go({ step: 'answer', block: flow.block, index: 0 })
  }

  switch (flow.step) {
    case 'consent':
      return <ConsentScreen onStart={() => { studyLog.add({ type: 'consent_given' }); go({ step: 'ready', block: 0, index: 0 }) }} />
    case 'ready':
      return <ReadyScreen part={flow.block + 1} tool={block.condition} intro={intro[block.repo]?.intro} scenario={intro[block.repo]?.scenario} onStart={startBlock} />
    case 'answer':
      return data && data.answer.id === answerId ? (
        <StudyScreen key={answerId} answer={data.answer} repo={data.repo} condition={block.condition} log={log}
          progress={{ index: flow.index + 1, total: block.answers.length }}
          onSubmit={() => go(flow.index + 1 < block.answers.length
            ? { step: 'answer', block: flow.block, index: flow.index + 1 }
            : { step: 'tlx', block: flow.block, index: 0 })} />
      ) : <p className="h-full bg-[var(--c-bg)] p-6 text-neutral-400">Loading…</p>
    case 'tlx':
      return <TlxScreen key={flow.block} onSubmit={(ratings) => {
        studyLog.add({ type: 'tlx_submitted', block: flow.block + 1, condition: block.condition, repo: block.repo, ratings })
        go(flow.block === 0 ? { step: 'switch', block: 0, index: 0 } : { step: 'feedback', block: 1, index: 0 })
      }} />
    case 'switch':
      return <SwitchScreen onContinue={() => go({ step: 'ready', block: 1, index: 0 })} />
    case 'feedback':
      return <FeedbackScreen onSubmit={(text) => {
        studyLog.add({ type: 'feedback_submitted', text })
        go({ step: 'thanks', block: 1, index: 0 })
      }} />
    case 'thanks':
      return <ThanksScreen />
  }
}
