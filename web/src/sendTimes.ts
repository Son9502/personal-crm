// When things go out, said in your time and theirs: a contact's clock, a draft's send
// time (their time, then the same moment here), and a holiday's send time.
import { addMinutes, fmtClock, fmtDay, prefs } from './prefs.ts'
import type { LocalSend, OutboxItem } from './types.ts'

/** The time now in a time zone, in your time format; "?" for a zone the browser doesn't know. */
export function theirClock(zone: string, now: Date = new Date()): string {
  try {
    const parts = new Intl.DateTimeFormat('en-US', { timeZone: zone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
      .formatToParts(now)
    const get = (t: string) => parts.find((p) => p.type === t)?.value ?? '00'
    return fmtClock(`${get('hour')}:${get('minute')}`)
  } catch { return '?' }
}

/** "Dec 9, 4:05 PM" in this Mac's time zone, from an ISO time with an offset. */
export function localWhen(iso: string): string {
  const t = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  const day = `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`
  return `${fmtDay(day, false)}, ${fmtClock(`${t.getHours()}:${t.getMinutes()}`)}`
}

/** A draft for someone with a time zone, going with the daily run (or spread out). */
export function localSendText(s: LocalSend): string {
  return s.their_until
    ? `between ${fmtClock(s.their_time)} and ${fmtClock(s.their_until)} their time (from ${localWhen(s.your_time)} here)`
    : `at ${fmtClock(s.their_time)} their time (${localWhen(s.your_time)} here)`
}

/** A draft with its own send time, or a holiday's. */
export function sendTimeText(s: NonNullable<OutboxItem['send_time']>): string {
  const when = s.until ? `between ${fmtClock(s.at)} and ${fmtClock(s.until)}` : `at ${fmtClock(s.at)}`
  const zone = s.timezone ? ` their time (${s.until ? 'from ' : ''}${localWhen(s.your_time)} here)` : ''
  return `${when}${zone}${s.own ? '' : " · the holiday's time"}`
}

/** Minutes a holiday's send time is spread over (0: all at once). */
export function spreadOf(h: { send_at?: string | null; send_exact?: boolean }): number {
  return h.send_at && !h.send_exact ? Number(prefs().send_spread) || 0 : 0
}

/** When a holiday's messages go, for its page. */
export function holidaySendText(h: { send_at?: string | null; send_exact?: boolean }): string {
  if (!h.send_at) return 'at your daily run time'
  const spread = spreadOf(h)
  return spread
    ? `between ${fmtClock(h.send_at)} and ${fmtClock(addMinutes(h.send_at, spread))} on the day, `
      + 'each person at their own minute (their time, for people with a time zone)'
    : `at ${fmtClock(h.send_at)} on the day, all at once (their time, for people with a time zone)`
}
