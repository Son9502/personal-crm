// How you met someone, in words (the How you met card).
import { fmtDay } from './prefs.ts'
import type { HowMet } from './types.ts'

/** "in 2019", "in June 2019" or "on Sep 23, 2019" (your date format). */
export function metWhen(on: string): string {
  if (on.length === 4) return `in ${on}`
  if (on.length === 7) {
    const [y, m] = on.split('-').map(Number)
    return `in ${new Date(y, m - 1, 1).toLocaleString('en-US', { month: 'long' })} ${y}`
  }
  return `on ${fmtDay(on)}`
}

/** "You met Sam at UW in 2019, through Jo Park." */
export function sentenceOf(h: HowMet, first: string): string {
  const where = [h.place && `at ${h.place}`, h.on && metWhen(h.on)].filter(Boolean).join(' ')
  const through = h.through ? `through ${h.through.name}` : ''
  return `You met ${first}${where ? ` ${where}` : ''}${where && through ? ',' : ''}${through ? ` ${through}` : ''}.`
}

function escape(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/** `word` on its own in `text` (not inside a longer word). caseless: any case; else as written. */
function says(text: string, word: string, caseless: boolean): boolean {
  return new RegExp(`(?<![\\p{L}\\p{N}])${escape(word)}(?![\\p{L}\\p{N}])`, caseless ? 'iu' : 'u').test(text)
}

/** People a description mentions, to offer as "was there too" (never added by itself): a
 *  whole name in any case ("jo park"), or a first name or nickname of 3+ letters written
 *  with its capital ("Jo" is too short; "will" isn't Will). Not `skip`, you, archived people
 *  or group chats. Whole names first, then by name; at most 6. */
export function mentioned<C extends { id: number; name: string; first: string | null; nickname: string | null;
  kind: string; is_me: boolean; archived_at: string | null }>(text: string, contacts: C[], skip: number[]): C[] {
  if (!text.trim()) return []
  const scored: [number, C][] = []
  for (const c of contacts) {
    if (c.kind !== 'person' || c.is_me || c.archived_at || skip.includes(c.id)) continue
    const full = c.name.trim()
    if (full.includes(' ') && says(text, full, true)) { scored.push([0, c]); continue }
    const short = [c.first ?? full.split(' ')[0], c.nickname].filter((w): w is string => !!w && w.length >= 3)
    if (short.some((w) => says(text, w, false))) scored.push([1, c])
  }
  return scored.sort((a, b) => a[0] - b[0] || a[1].name.localeCompare(b[1].name)).slice(0, 6).map(([, c]) => c)
}
