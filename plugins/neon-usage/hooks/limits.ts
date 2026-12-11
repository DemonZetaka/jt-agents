// Combines plan limit readings from different sessions, without calling the model.
// Each session only learns the limits from its own latest reply, so they share them.

import type { Usage } from '../types'

type Limit = Usage['limits'][number]

/** The more up to date of two readings of the same limit. */
const newer = (shared: Limit, own: Limit): Limit => {
  // Without reset times there is nothing to compare, so trust this session.
  if (!shared.resetsAt || !own.resetsAt) return own
  const gap = Date.parse(own.resetsAt) - Date.parse(shared.resetsAt)
  // A later reset time means a newer window.
  if (Math.abs(gap) > 60000) return gap > 0 ? own : shared
  // Within one window usage only climbs, so the higher figure is the later one.
  return own.percentUsed >= shared.percentUsed ? own : shared
}

export const merge = (shared: Limit[], own: Limit[]): Limit[] => {
  const byKind = new Map(shared.map(l => [l.kind, l]))
  for (const l of own) {
    const seen = byKind.get(l.kind)
    byKind.set(l.kind, seen ? newer(seen, l) : l)
  }
  return [...byKind.values()]
}

/** A window whose reset time has passed starts again from zero. */
export const expire = (limits: Limit[], now: number): Limit[] =>
  limits.map(l => (l.resetsAt && Date.parse(l.resetsAt) <= now ? { kind: l.kind, percentUsed: 0 } : l))
