// Types and loaders for the files written by code/pipeline/export.py.
// Everything here is public study data. Labels and ground truth are never loaded.

export type Range = { file: string; start: number; end: number }

export type Panel = {
  searched_for: string[]
  read: { file: string; lines: string[] }[]
  // cue: one sentence on what the developer will find there (detector panels only), shown under the item once it is opened.
  not_explored: (Range & { name?: string; cue?: string })[]
}

// match is the words in the question that show the term on hover.
export type Term = { term: string; text: string; match?: string }

export type Answer = {
  id: string
  repo: string
  prompt: string
  // Short explanations of the terms in the question, shown when hovering their words (both tools).
  terms?: Term[]
  answer_markdown: string
  cited_lines: Range[]
  panel: Panel
}

export type RepoSnapshot = {
  repo: string
  // A few sentences about the project, shown on the ready screen of its block.
  intro?: string
  // The participant's situation for this project, shown on the ready screen.
  scenario?: Scenario | null
  files: Record<string, string>
  skipped: Record<string, string>
  // HTML preview of each .rst file, made by export.py with docutils.
  rendered?: Record<string, string>
}

// first is shown when the project is part 1, next when it is part 2 (it continues the story).
export type Scenario = { first: string; next: string; lead: string; items: string[] }

const base = import.meta.env.BASE_URL

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${base}data/${path}`)
  if (!res.ok) throw new Error(`Could not load ${path} (${res.status})`)
  return res.json() as Promise<T>
}

export const loadIndex = () => getJson<Record<string, string[]>>('answers/index.json')
export const loadAnswer = (id: string) => getJson<Answer>(`answers/${id}.json`)

const repoCache = new Map<string, Promise<RepoSnapshot>>()
export function loadRepo(repo: string) {
  if (!repoCache.has(repo)) repoCache.set(repo, getJson<RepoSnapshot>(`repos/${repo}.json`))
  return repoCache.get(repo)!
}

export function languageFor(file: string) {
  const ext = file.split('.').pop()?.toLowerCase()
  const map: Record<string, string> = {
    py: 'python', pyi: 'python', pyx: 'python', pxd: 'python', md: 'markdown', rst: 'rst',
    json: 'json', toml: 'toml', cfg: 'ini', ini: 'ini', yml: 'yaml', yaml: 'yaml', sql: 'sql',
    js: 'javascript', html: 'html', css: 'css', sh: 'shellscript',
  }
  return map[ext ?? ''] ?? 'plaintext'
}
