import type { SendResult, TagChanges } from './types.ts'

/** The usual names for a number or email (any other words work too). */
export const NUMBER_NAMES = ['Mobile', 'iPhone', 'Home', 'Work', 'Main', 'School', 'Other']

/** "family, college" -> ["family", "college"] */
export function splitTags(text: string): string[] {
  return text.split(',').map((t) => t.trim()).filter(Boolean)
}

/** What a send-now result means, in words. */
export function describeSend(r: SendResult): string {
  switch (r.outcome) {
    case 'sent': return 'Sent.'
    case 'dry run': return 'Dry run (CRM_DRY_RUN=1): only printed in the crm serve terminal, not sent.'
    case 'unknown': return r.error?.startsWith('The attachment was handed to Messages')
      ? 'The attachment is with Messages but not confirmed yet. The text goes as soon as it is (checked every 5 minutes).'
      : 'The send timed out, so it may or may not have gone out. Check Messages.'
    case 'failed': return `Not sent: ${r.error ?? 'unknown error'}`
  }
}

/** What a tag change did to who gets which holidays, e.g. "Gave 2 holiday(s)". */
export function describeChanges(c: Partial<TagChanges>): string {
  const parts: string[] = []
  if (c.added) parts.push(`gave ${c.added} holiday occasion(s)`)
  if (c.removed) parts.push(`took back ${c.removed}`)
  if (c.retired) parts.push(`skipped ${c.retired} pending message(s)`)
  return parts.length ? parts.join(', ').replace(/^./, (m) => m.toUpperCase()) + '.' : ''
}

/** Holidays and tags are addressed by name in the API; names can hold spaces and '. */
export const enc = encodeURIComponent

/** A day n days from today, as YYYY-MM-DD in local time. Call from event handlers. */
export function daysFromToday(n: number): string {
  const d = new Date()
  d.setDate(d.getDate() + n)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** "today", "tomorrow", "in 5 days", "yesterday", "4 days overdue". */
export function whenText(daysLeft: number): string {
  if (daysLeft === 0) return 'today'
  if (daysLeft === 1) return 'tomorrow'
  if (daysLeft > 1) return `in ${daysLeft} days`
  return daysLeft === -1 ? 'yesterday' : `${-daysLeft} days overdue`
}

/** Interval choices for reaching out, in days. */
export const INTERVALS: [number, string][] = [
  [7, 'Every week'], [14, 'Every 2 weeks'], [30, 'Every month'], [60, 'Every 2 months'],
  [90, 'Every 3 months'], [180, 'Every 6 months'], [365, 'Every year'],
]

/** A gap in days, said simply: "9 days", "3 weeks", "2 months", "a year". */
export function gapText(days: number): string {
  if (days < 14) return days === 1 ? '1 day' : `${days} days`
  if (days < 60) return `${Math.round(days / 7)} weeks`
  if (days < 365) return `${Math.round(days / 30)} months`
  const years = Math.round(days / 365)
  return years === 1 ? 'a year' : `${years} years`
}

/** "only in touch around Easter" -> "Only in touch around Easter". */
export function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** What a holiday message or an occasion's template can say. The second row comes from what
 *  Carmen knows (family, birthday year, how you met); someone without one gets another message
 *  or the default, never a blank. */
export const PLACEHOLDERS = '{first} {last} {name} {label} {greeting} {years} · from what Carmen knows: {partner} {kids} {age} {nth} {years_known} {met_at} {term}'
