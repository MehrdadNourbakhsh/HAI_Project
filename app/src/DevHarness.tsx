// Development harness (open the app with ?dev). Shows the study screen for one answer,
// with a small bar to switch the answer and the tool, to check answers and panels.
import { useCallback, useEffect, useState } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { type Answer, type RepoSnapshot, loadAnswer, loadIndex, loadRepo } from '@/lib/data'
import { ensureMonaco } from '@/lib/monaco'
import { studyLog } from '@/lib/studyLog'
import { StudyScreen } from '@/study/StudyScreen'
import type { AnswerResult, Condition, LogEvent } from '@/study/types'

const DEFAULT_ANSWER = 'peewee_q4'

export function DevHarness() {
  const [ids, setIds] = useState<string[]>([])
  const [index, setIndex] = useState<Record<string, string[]>>({})
  const [answerId, setAnswerId] = useState(DEFAULT_ANSWER)
  const [condition, setCondition] = useState<Condition>('B')
  const [data, setData] = useState<{ answer: Answer; repo: RepoSnapshot } | null>(null)
  const [result, setResult] = useState<AnswerResult | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    loadIndex().then((idx) => { setIndex(idx); setIds(Object.values(idx).flat()) }).catch((e) => setError(String(e)))
  }, [])

  useEffect(() => {
    setData(null)
    loadAnswer(answerId)
      .then(async (answer) => {
        const [repo] = await Promise.all([loadRepo(answer.repo), ensureMonaco()])
        setData({ answer, repo })
      })
      .catch((e) => setError(String(e)))
  }, [answerId])

  const [count, setCount] = useState(studyLog.count())
  const log = useCallback((e: LogEvent) => {
    studyLog.add(e, { answerId, condition })
    setCount(studyLog.count())
  }, [answerId, condition])

  if (error) return <p className="p-6 text-red-400">{error}</p>

  return (
    <>
      <div className="flex h-full flex-col">
        {import.meta.env.DEV && (
          <div className="flex items-center gap-3 bg-amber-950 px-3 py-1 text-[12px] text-amber-100">
            <span className="font-semibold">Dev only</span>
            <select className="rounded bg-black/30 px-1" value={answerId} onChange={(e) => setAnswerId(e.target.value)}>
              {ids.map((id) => <option key={id}>{id}</option>)}
            </select>
            <select className="rounded bg-black/30 px-1" value={condition} onChange={(e) => setCondition(e.target.value as Condition)}>
              <option value="A">Tool A (baseline)</option>
              <option value="B">Tool B (panel)</option>
            </select>
            <span className="text-amber-300/70">
              Session {studyLog.session().participant} · {count} events saved
            </span>
            <button type="button" className="rounded bg-black/30 px-2 hover:bg-black/50" onClick={() => studyLog.download()}>
              Download log
            </button>
            <button type="button" className="rounded bg-black/30 px-2 hover:bg-black/50"
              onClick={() => { studyLog.restart(); setCount(studyLog.count()) }}>
              New session
            </button>
          </div>
        )}
        <div className="min-h-0 flex-1">
          {data ? (
            <StudyScreen key={`${answerId}-${condition}`} answer={data.answer} repo={data.repo}
              condition={condition} log={log} onSubmit={setResult}
              progress={(() => {
                const list = index[data.answer.repo] ?? []
                return { index: list.indexOf(answerId) + 1, total: list.length }
              })()} />
          ) : (
            <p className="p-6 text-neutral-400">Loading…</p>
          )}
        </div>
      </div>
      <Dialog open={!!result} onOpenChange={(o) => !o && setResult(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Submitted (dev view)</DialogTitle></DialogHeader>
          <pre className="overflow-auto rounded bg-black/30 p-3 text-xs">{JSON.stringify(result, null, 2)}</pre>
        </DialogContent>
      </Dialog>
    </>
  )
}
