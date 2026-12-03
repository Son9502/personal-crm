// Dates from the API are plain YYYY-MM-DD days, compared in local time.
import { fmtDay } from './prefs.ts'

function parseDay(day: string): Date {
  const [y, m, d] = day.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function daysFromToday(day: string): number {
  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.round((parseDay(day).getTime() - today.getTime()) / 86_400_000)
}

export function friendlyDay(day: string): string {
  const n = daysFromToday(day)
  const weekday = parseDay(day).toLocaleDateString(undefined, { weekday: 'short' })
  const date = `${weekday}, ${fmtDay(day, n < -300 || n > 300)}`  // the year only when it's far off
  if (n === 0) return `${date} · today`
  if (n === 1) return `${date} · tomorrow`
  if (n > 1) return `${date} · in ${n} days`
  if (n === -1) return `${date} · yesterday`
  return `${date} · ${-n} days ago`
}

/** Today as YYYY-MM-DD in local time. */
export function todayIso(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** "2026-11" -> "Nov" (or "Nov 2026" with the year). */
export function monthLabel(month: string, withYear = false): string {
  const [y, m] = month.split('-').map(Number)
  return new Date(y, m - 1, 1).toLocaleDateString(undefined,
    withYear ? { month: 'short', year: 'numeric' } : { month: 'short' })
}
