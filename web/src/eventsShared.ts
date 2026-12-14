import { fmtClock, fmtDay } from './prefs.ts'

export const DEFAULT_FOLLOW_UP = 'So good to see you at {event}, {first}!'

export function localToday(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** "Sat 5 Dec 2026, 7:00 PM–10:00 PM" in the date and time format from Settings. */
export function eventWhen(e: { day: string; starts_at: string | null; ends_at: string | null }): string {
  if (!e.starts_at) return fmtDay(e.day)
  return `${fmtDay(e.day)}, ${fmtClock(e.starts_at)}${e.ends_at ? `–${fmtClock(e.ends_at)}` : ''}`
}
