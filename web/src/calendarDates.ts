// Days for the Calendar, as YYYY-MM-DD in local time (no time zones, no hours).

const pad = (n: number) => String(n).padStart(2, '0')
export function toDate(day: string): Date {
  const [y, m, d] = day.split('-').map(Number)
  return new Date(y, m - 1, d)
}
export function toIso(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
export function addDays(day: string, n: number): string {
  const d = toDate(day)
  d.setDate(d.getDate() + n)
  return toIso(d)
}
export function weekStartOf(day: string, mondayFirst: boolean): string {
  const back = (toDate(day).getDay() - (mondayFirst ? 1 : 0) + 7) % 7
  return addDays(day, -back)
}
/** The 1st of the month n months away (so Jan 31 + 1 is Feb 1, not Mar 3). */
export function addMonths(day: string, n: number): string {
  const d = toDate(day)
  return toIso(new Date(d.getFullYear(), d.getMonth() + n, 1))
}
/** A real day written YYYY-MM-DD (not 2026-02-31, which a Date would roll into March). */
export function isDay(text: string | null): text is string {
  return !!text && /^\d{4}-\d\d-\d\d$/.test(text) && toIso(toDate(text)) === text
}

/** The days shown: a whole month as full weeks, or one week. */
export function range(view: 'month' | 'week', anchor: string, mondayFirst: boolean): { start: string; end: string } {
  if (view === 'week') {
    const start = weekStartOf(anchor, mondayFirst)
    return { start, end: addDays(start, 6) }
  }
  const first = anchor.slice(0, 8) + '01'
  const last = addDays(addMonths(first, 1), -1)
  const start = weekStartOf(first, mondayFirst)
  const end = addDays(weekStartOf(last, mondayFirst), 6)
  return { start, end }
}

export function daysBetween(start: string, end: string): string[] {
  const out: string[] = []
  for (let d = start; d <= end; d = addDays(d, 1)) out.push(d)
  return out
}
