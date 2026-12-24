// The study log for one session, kept in the browser (the app is static and has no server).
// Every event is saved to localStorage as it happens, so a reload or a crash loses nothing,
// and the whole log is downloaded as a JSON file at the end of the session.
import type { Condition, LogEvent } from '@/study/types'

export type SessionInfo = { sessionId: string; participant: string; startedAt: string }
export type LoggedEvent = { seq: number; at: string; t: number; answerId?: string; condition?: Condition; event: LogEvent }
// Where the participant is in the session, so a reload continues at the same screen.
export type Flow = { step: 'consent' | 'ready' | 'answer' | 'tlx' | 'switch' | 'feedback' | 'thanks'; block: number; index: number }
type Stored = { session: SessionInfo; events: LoggedEvent[]; finished: boolean; flow?: Flow }

const CURRENT = 'negspace-current-session'
const keyOf = (id: string) => `negspace-log-${id}`

function save(data: Stored) {
  try {
    localStorage.setItem(keyOf(data.session.sessionId), JSON.stringify(data))
    localStorage.setItem(CURRENT, data.session.sessionId)
  } catch (e) {
    console.error('[study] could not save the log', e)
  }
}

function load(): Stored | null {
  try {
    const id = localStorage.getItem(CURRENT)
    const raw = id && localStorage.getItem(keyOf(id))
    return raw ? (JSON.parse(raw) as Stored) : null
  } catch {
    return null
  }
}

function start(): Stored {
  const participant = participantInLink()
  const data: Stored = {
    session: { sessionId: crypto.randomUUID(), participant, startedAt: new Date().toISOString() },
    events: [],
    finished: false,
  }
  save(data)
  return data
}

// A stored session continues only if it is unfinished and belongs to the participant ID in the link.
// A different ID, or reset=1 in the link (for the researcher, when someone has to start again), starts
// a new session. The old log stays in the browser and is not deleted. reset=1 is then removed from
// the address, so a later reload continues the new session instead of starting over again.
function participantInLink() {
  const params = new URLSearchParams(location.search)
  return params.get('pid') ?? params.get('p') ?? 'unknown'
}

let data: Stored = (() => {
  const params = new URLSearchParams(location.search)
  const reset = params.get('reset') === '1'
  if (reset) {
    params.delete('reset')
    const q = params.toString()
    history.replaceState(null, '', `${location.pathname}${q ? `?${q}` : ''}${location.hash}`)
  }
  const old = load()
  return old && !old.finished && !reset && old.session.participant === participantInLink() ? old : start()
})()

function add(event: LogEvent, context: { answerId?: string; condition?: Condition } = {}) {
  const now = Date.now()
  data.events.push({ seq: data.events.length + 1, at: new Date(now).toISOString(),
                     t: now - Date.parse(data.session.startedAt), ...context, event })
  save(data)
  if (import.meta.env.DEV) console.log('[study]', event)
}

// A reload continues the same session, and the log notes it.
add(data.events.length ? { type: 'page_reloaded' } : { type: 'session_started' })

export const studyLog = {
  add,
  session: () => data.session,
  count: () => data.events.length,
  isFinished: () => data.finished,
  flow: () => data.flow,
  setFlow(flow: Flow) {
    data.flow = flow
    save(data)
  },
  download() {
    const blob = new Blob([JSON.stringify({ ...data.session, events: data.events }, null, 2)], { type: 'application/json' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `negspace_${data.session.participant}_${data.session.sessionId.slice(0, 8)}.json`
    a.click()
    URL.revokeObjectURL(a.href)
  },
  finish() {
    add({ type: 'session_finished' })
    data.finished = true
    save(data)
  },
  // Development only, to start over without clearing the browser by hand.
  restart() {
    data = start()
    add({ type: 'session_started' })
  },
}
