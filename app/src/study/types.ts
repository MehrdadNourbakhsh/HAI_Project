import type { Range } from '@/lib/data'

export type Condition = 'A' | 'B'
export type Judgment = 'complete' | 'incomplete' | null
export type OpenSource = 'tree' | 'citation' | 'panel' | 'explored' | 'search' | 'location' | 'definition'

// What the participant submits for one answer.
export type AnswerResult = {
  answerId: string
  condition: Condition
  judgment: Exclude<Judgment, null>
  missingLocations: Range[]
  confidence: number
  timeMs: number
}

// Events for the study log (stored by lib/studyLog.ts).
export type LogEvent =
  | { type: 'session_started' }
  | { type: 'page_reloaded' }
  | { type: 'session_finished' }
  | { type: 'consent_given' }
  | { type: 'block_started'; block: number; condition: Condition; repo: string; order: number; answers: string[] }
  | { type: 'feedback_submitted'; text: string }
  | { type: 'tlx_submitted'; block: number; condition: Condition; repo: string; ratings: Record<string, number> }
  | { type: 'question_sent'; answerId: string; condition: Condition }
  | { type: 'answer_shown'; answerId: string; condition: Condition }
  | { type: 'file_opened'; file: string; source: OpenSource }
  | { type: 'explored_toggled'; open: boolean }
  | { type: 'explored_item_clicked'; file: string; start: number; end: number }
  | { type: 'definition_shown' }
  | { type: 'term_shown'; term: string }
  | { type: 'sidebar_tab'; tab: 'explorer' | 'search' }
  | { type: 'search_run'; query: string; matchCase: boolean; wholeWord: boolean; results: number; files: number; fromEditor: boolean }
  // Ctrl or Cmd click on a name. result is definition when it jumped to the only definition, usages when it listed matches.
  | { type: 'usages_requested'; word: string; file: string; line: number; result: 'definition' | 'usages' }
  | { type: 'panel_opened' }
  | { type: 'panel_closed' }
  | { type: 'panel_item_clicked'; part: 'read' | 'not_explored'; file: string; start: number; end: number }
  | { type: 'judgment_changed'; judgment: Exclude<Judgment, null> }
  | { type: 'missing_location_marked'; file: string; start: number; end: number }
  // One mark removed (file and lines), or all marks cleared when the participant switches to Complete (all: true).
  | { type: 'missing_location_cleared'; file?: string; start?: number; end?: number; all?: boolean }
  | { type: 'confidence_set'; value: number }
  | { type: 'preview_toggled'; file: string; on: boolean }
  | { type: 'answer_submitted'; result: AnswerResult }

export type Log = (event: LogEvent) => void
