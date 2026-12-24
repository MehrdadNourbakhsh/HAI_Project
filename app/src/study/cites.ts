// Find file:line references in the agent's answer and match them to files in
// the repository snapshot. Uses the same rules as code/pipeline/export.py.
import type { Range } from '@/lib/data'

export const CITE_RE =
  /([\w.-]+(?:[\\/][\w.-]+)*\.(?:py|pyi|rst|md|txt|toml|cfg|ini|sql|pyx)):(\d+)(?:\s*(?:-|–|to)\s*(\d+))?/g

export function resolvePath(path: string, files: Record<string, string>, preferred: Set<string>) {
  const p = path.replace(/\\/g, '/').replace(/^\.?\//, '')
  if (p in files) return p
  let hits = Object.keys(files).filter((f) => f.endsWith('/' + p))
  if (hits.length > 1) hits = hits.filter((f) => preferred.has(f))
  return hits.length === 1 ? hits[0] : null
}

export function parseCite(text: string, files: Record<string, string>, preferred: Set<string>): Range | null {
  CITE_RE.lastIndex = 0
  const m = CITE_RE.exec(text)
  if (!m) return null
  const file = resolvePath(m[1], files, preferred)
  if (!file) return null
  const start = Number(m[2])
  const end = m[3] ? Math.max(start, Number(m[3])) : start
  return { file, start, end }
}

// Turn citations that are not already inside code into markdown links, so the
// renderer can make them clickable. Code fences and inline code are left as
// they are (inline code citations are handled by the code renderer).
export function linkCitations(markdown: string) {
  return markdown
    .split(/(```[\s\S]*?```|`[^`\n]+`)/g)
    .map((part) =>
      part.startsWith('`')
        ? part
        : part.replace(CITE_RE, (m) => `[${m}](#cite=${encodeURIComponent(m)})`),
    )
    .join('')
}
