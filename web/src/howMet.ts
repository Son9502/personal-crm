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
