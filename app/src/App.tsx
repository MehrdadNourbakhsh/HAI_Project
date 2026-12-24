// The study app. Participants get the session (?pid=P03). In development, ?dev opens the
// harness for checking single answers, and a small bar can restart the session or download the log.
import { TooltipProvider } from '@/components/ui/tooltip'
import { studyLog } from '@/lib/studyLog'
import { THEME } from '@/lib/theme'
import { DevHarness } from './DevHarness'
import { Session } from './session/Session'

const DEV = import.meta.env.DEV
const harness = DEV && new URLSearchParams(location.search).has('dev')

export default function App() {
  return (
    <TooltipProvider>
      <div className={`${THEME === 'dark' ? 'dark' : ''} flex h-screen flex-col`}>
        {DEV && !harness && (
          <div className="flex shrink-0 items-center gap-3 bg-amber-950 px-3 py-1 text-[12px] text-amber-100">
            <span className="font-semibold">Dev only</span>
            <span className="text-amber-300/70">Participant {studyLog.session().participant}</span>
            <button type="button" className="rounded bg-black/30 px-2 hover:bg-black/50" onClick={() => studyLog.download()}>
              Download log
            </button>
            <button type="button" className="rounded bg-black/30 px-2 hover:bg-black/50"
              onClick={() => { studyLog.restart(); location.reload() }}>
              New session
            </button>
          </div>
        )}
        <div className="min-h-0 flex-1">{harness ? <DevHarness /> : <Session />}</div>
      </div>
    </TooltipProvider>
  )
}
