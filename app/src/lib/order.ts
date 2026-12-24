// Counterbalancing (Step 2.5). The participant ID picks one of four fixed orders, so each tool comes
// first equally often and each tool is paired with each project equally often. The ID also seeds the
// random order of the answers within each block, so the same ID always gives the same session.
import type { Condition } from '@/study/types'

export type Block = { condition: Condition; repo: string; answers: string[] }

// Order index from the number in the ID: P01 gets order 0, P02 order 1, and so on.
const ORDERS: { condition: Condition; repo: 'marshmallow' | 'peewee' }[][] = [
  [{ condition: 'A', repo: 'marshmallow' }, { condition: 'B', repo: 'peewee' }],
  [{ condition: 'B', repo: 'marshmallow' }, { condition: 'A', repo: 'peewee' }],
  [{ condition: 'A', repo: 'peewee' }, { condition: 'B', repo: 'marshmallow' }],
  [{ condition: 'B', repo: 'peewee' }, { condition: 'A', repo: 'marshmallow' }],
]

function seededRandom(seed: string) {
  let h = 2166136261
  for (const c of seed) h = Math.imul(h ^ c.charCodeAt(0), 16777619)
  return () => {
    h = (h + 0x6d2b79f5) | 0
    let t = Math.imul(h ^ (h >>> 15), 1 | h)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function shuffle<T>(items: T[], seed: string) {
  const out = [...items]
  const rand = seededRandom(seed)
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]]
  }
  return out
}

export function orderIndex(pid: string) {
  const n = Number(pid.match(/\d+/)?.[0] ?? '1')
  return (((n - 1) % ORDERS.length) + ORDERS.length) % ORDERS.length
}

export function sessionPlan(pid: string, index: Record<string, string[]>): Block[] {
  return ORDERS[orderIndex(pid)].map((b, i) => ({ ...b, answers: shuffle(index[b.repo] ?? [], `${pid}-${i}`) }))
}
