// Your settings (Settings page): how the app looks, how dates read, results per page.
// Kept on the server; a copy in localStorage is applied before the first paint so the
// page doesn't flash the defaults. Date and time helpers here read the current settings.

export interface Prefs {
  font: string
  text_size: string
  theme: string
  accent: string
  date_format: string
  time_format: string
  week_start: string
  send_spread: string
  page_size: string
  /** Importing contacts: start with everyone ticked ('all') or no one ('none'). */
  import_ticked: string
  /** 'off': no reach-out reminders for anyone. */
  reach_out: string
  tidy_archive_months: string
  tidy_protected_months: string
  tidy_add_min: string
  /** Days after their day that the daily run erases skipped messages; '0' never. */
  erase_skipped_days: string
  whatsapp_nudges: string
  nudge_night: string
  /** Improve → Personalize may use: 'all', 'basic' (family and how you met) or 'off'. */
  personalize: string
  /** 'on': reword default drafts with the local model as they're made. */
  match_style: string
  reword_drafts: string
  daily_run_time: string
}

export interface PrefsInfo {
  values: Prefs
  defaults: Prefs
  choices: Record<string, { value: string; label: string }[]>
  daily_run: { earliest: string; latest: string; early: string; last_scheduled_run: string | null }
}

export const DEFAULT_PREFS: Prefs = {
  font: 'system', text_size: 'medium', theme: 'system', accent: 'green',
  date_format: 'mdy_text', time_format: '12h', week_start: 'sunday', send_spread: '0', page_size: '25', import_ticked: 'all', reach_out: 'on',
  tidy_archive_months: '12', tidy_protected_months: '36', tidy_add_min: '10', erase_skipped_days: '30', whatsapp_nudges: 'on', nudge_night: 'send', personalize: 'all', match_style: 'off', reword_drafts: 'off', daily_run_time: '09:05',
}

const CACHE = 'prefs'
let current: Prefs = DEFAULT_PREFS

function cached(): Prefs {
  try {
    const saved = JSON.parse(localStorage.getItem(CACHE) ?? 'null') as Partial<Prefs> | null
    return { ...DEFAULT_PREFS, ...(saved ?? {}) }
  } catch {
    return DEFAULT_PREFS
  }
}

/** Use these settings: on the page (theme, accent, font, size) and in the date helpers. */
export function applyPrefs(p: Prefs): void {
  current = p
  const root = document.documentElement
  root.dataset.theme = p.theme
  root.dataset.accent = p.accent
  root.dataset.font = p.font
  root.dataset.size = p.text_size
  try { localStorage.setItem(CACHE, JSON.stringify(p)) } catch { /* storage off */ }
}

/** Before the app draws: the last settings this browser saw. */
export function applyCachedPrefs(): void {
  applyPrefs(cached())
}

export function prefs(): Prefs {
  return current
}

/** Results per page to start with (0 = All). */
export function defaultPageSize(): number {
  return Number(current.page_size) || 0
}

// ---------- dates and times ----------

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const pad = (n: number) => String(n).padStart(2, '0')

/** A day (YYYY-MM-DD, or a timestamp starting with one) in your date format.
 *  withYear: false leaves the year out ("Dec 2", "02/12"). */
export function fmtDay(day: string | null | undefined, withYear = true, empty = 'never'): string {
  if (!day) return empty
  const md = /^(\d\d)-(\d\d)$/.exec(day)  // a date without a year: MM-DD
  if (md) return fmtDay(`2000-${md[1]}-${md[2]}`, false)
  const [y, m, d] = day.slice(0, 10).split('-').map(Number)
  if (!y || !m || !d) return day
  const mon = MONTHS[m - 1]
  switch (current.date_format) {
    case 'dmy_text': return withYear ? `${d} ${mon} ${y}` : `${d} ${mon}`
    case 'iso': return withYear ? `${y}-${pad(m)}-${pad(d)}` : `${pad(m)}-${pad(d)}`
    case 'mdy': return withYear ? `${pad(m)}/${pad(d)}/${y}` : `${pad(m)}/${pad(d)}`
    case 'dmy': return withYear ? `${pad(d)}/${pad(m)}/${y}` : `${pad(d)}/${pad(m)}`
    default: return withYear ? `${mon} ${d}, ${y}` : `${mon} ${d}`
  }
}

/** "HH:MM" plus some minutes, as "HH:MM" (past midnight wraps around). */
export function addMinutes(hhmm: string, minutes: number): string {
  const [h, m] = hhmm.split(':').map(Number)
  const total = h * 60 + m + minutes
  return `${String(Math.floor(total / 60) % 24).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

/** "HH:MM" in your time format: "9:05 AM" or "09:05". */
export function fmtClock(hhmm: string): string {
  const [h, m] = hhmm.split(':').map(Number)
  if (current.time_format === '24h') return `${pad(h)}:${pad(m)}`
  return `${h % 12 || 12}:${pad(m)} ${h < 12 ? 'AM' : 'PM'}`
}

/** A UTC timestamp from the server ("2026-12-02 16:52:10") as your local date and time. */
export function fmtDateTime(utc: string | null | undefined, empty = 'never'): string {
  if (!utc) return empty
  const t = new Date(utc.replace(' ', 'T') + (/[zZ]|[+-]\d\d:?\d\d$/.test(utc) ? '' : 'Z'))
  if (Number.isNaN(t.getTime())) return utc
  const local = `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`
  return `${fmtDay(local)}, ${fmtClock(`${t.getHours()}:${t.getMinutes()}`)}`
}

/** A UTC timestamp from the server as your local day, in your date format. */
export function fmtUtcDay(utc: string | null | undefined, empty = 'never'): string {
  if (!utc) return empty
  if (utc.length <= 10) return fmtDay(utc, true, empty)
  const t = new Date(utc.replace(' ', 'T') + (/[zZ]|[+-]\d\d:?\d\d$/.test(utc) ? '' : 'Z'))
  if (Number.isNaN(t.getTime())) return fmtDay(utc, true, empty)
  return fmtDay(`${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`)
}
