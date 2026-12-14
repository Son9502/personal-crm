import DatePhrase from '../components/DatePhrase.tsx'
import { useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, get } from '../api.ts'
import { friendlyDay, todayIso } from '../dates.ts'
import { fmtClock, fmtDay, prefs } from '../prefs.ts'
import { PrefsContext } from '../prefsContext.ts'
import type { CalendarEvent, CalendarKind, CalendarResponse } from '../types.ts'

/** Birthdays, anniversaries and other dates, holidays, messages going out, follow-up
 *  reminders and who's due a message, by month or by week. Read-only: each item links to
 *  the page where you change it. */

const KINDS: { kind: CalendarKind; label: string }[] = [
  { kind: 'birthday', label: 'Birthdays' },
  { kind: 'anniversary', label: 'Anniversaries' },
  { kind: 'occasion', label: 'Other dates' },
  { kind: 'holiday', label: 'Holidays' },
  { kind: 'event', label: 'Events' },
  { kind: 'message', label: 'Messages' },
  { kind: 'reminder', label: 'Reminders' },
  { kind: 'reach_out', label: 'Reach out' },
]
const SHOWN_KEY = 'calendar:hidden'

const STATUS_TEXT: Record<string, string> = {
  draft: 'to review', approved: 'approved', sent: 'sent', failed: 'failed', unknown: 'check Messages',
}

// ---------- local-day helpers (YYYY-MM-DD, no time zones) ----------

const pad = (n: number) => String(n).padStart(2, '0')
function toDate(day: string): Date {
  const [y, m, d] = day.split('-').map(Number)
  return new Date(y, m - 1, d)
}
function toIso(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
function addDays(day: string, n: number): string {
  const d = toDate(day)
  d.setDate(d.getDate() + n)
  return toIso(d)
}
function weekStartOf(day: string, mondayFirst: boolean): string {
  const back = (toDate(day).getDay() - (mondayFirst ? 1 : 0) + 7) % 7
  return addDays(day, -back)
}
function addMonths(day: string, n: number): string {
  const d = toDate(day)
  return toIso(new Date(d.getFullYear(), d.getMonth() + n, 1))
}
function isDay(text: string | null): text is string {
  return !!text && /^\d{4}-\d\d-\d\d$/.test(text) && !Number.isNaN(toDate(text).getTime())
}

/** The days shown: a whole month as full weeks, or one week. */
function range(view: 'month' | 'week', anchor: string, mondayFirst: boolean): { start: string; end: string } {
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

function daysBetween(start: string, end: string): string[] {
  const out: string[] = []
  for (let d = start; d <= end; d = addDays(d, 1)) out.push(d)
  return out
}

// ---------- one item ----------

function chipText(e: CalendarEvent): string {
  switch (e.kind) {
    case 'birthday':
    case 'anniversary': {
      if (e.relation_id) return `${e.name}’s birthday`
      const other = e.with ? e.with.name : null
      if (e.me) return other ? `Your ${e.kind} with ${other}` : `Your ${e.kind}`
      return other ? `${e.name} and ${other}’s ${e.kind}` : `${e.name}’s ${e.kind}`
    }
    case 'occasion': return `${e.name}: ${e.title}`
    case 'holiday': return e.title
    case 'event': return e.time ? `${fmtClock(e.time)} ${e.title}` : e.title
    case 'message': return `To ${e.name}`
    case 'reminder': return `${e.name}: ${e.title}`
    case 'reach_out': return `Reach out: ${e.name}`
  }
}

/** Where a chip in the grid goes: the page you'd change that item on. */
function chipHref(e: CalendarEvent): string | null {
  switch (e.kind) {
    case 'event': return e.event_id ? `/events/${e.event_id}` : null
    case 'holiday': return e.holiday_id ? `/holidays/${e.holiday_id}` : null
    case 'message': return '/drafts'
    case 'reach_out': return '/reach-out'
    case 'birthday':
    case 'anniversary':
      if (e.relation_id) return `/contacts/${e.contact_id}?tab=people`
      return e.contact_id ? `/contacts/${e.contact_id}` : null
    default: return e.contact_id ? `/contacts/${e.contact_id}` : null
  }
}

function eventKey(e: CalendarEvent): string {
  return [e.day, e.kind, e.relation_id ? `r${e.relation_id}` : e.occasion_id ?? e.holiday_id ?? e.event_id ?? e.outbox_id ?? e.reminder_id ?? e.contact_id].join(':')
}

function isQuiet(e: CalendarEvent): boolean {
  return (e.kind === 'holiday' && e.people === 0) || (e.kind === 'reminder' && !!e.done)
    || (e.kind === 'message' && e.status === 'sent') || (e.kind === 'reach_out' && !e.due_now)
}

function Item({ e, today }: { e: CalendarEvent; today: string }) {
  const person = e.contact_id ? <Link to={`/contacts/${e.contact_id}`}>{e.name}</Link> : null
  const draftOn = e.draft_on && e.draft_on > today && e.day > today
    ? <span className="muted"> · draft made {fmtDay(e.draft_on, false)}</span> : null
  let body
  switch (e.kind) {
    case 'birthday':
    case 'anniversary':
      body = e.relation_id
        ? <><Link to={`/contacts/${e.contact_id}?tab=people`}>{e.name}</Link>’s birthday
          {e.detail && <span className="muted"> ({e.detail})</span>}</>
        : <><DatePhrase e={e} what={e.kind} />{e.detail && <span className="muted"> ({e.detail})</span>}{draftOn}
          {e.gift_ideas ? <> · <Link to={`/contacts/${e.contact_id}?tab=people`}>{e.gift_ideas} gift
            idea{e.gift_ideas > 1 ? 's' : ''}</Link></> : null}</>
      break
    case 'occasion':
      body = <>{person}: {e.title}{e.detail && <span className="muted"> ({e.detail})</span>}{draftOn}</>
      break
    case 'holiday':
      body = <><Link to={`/holidays/${e.holiday_id}`}>{e.title}</Link>
        <span className="muted"> · {e.people === 0 ? 'nobody gets it' : `${e.people} ${e.people === 1 ? 'person' : 'people'}`}</span>
        {e.people ? draftOn : null}</>
      break
    case 'event':
      body = <>{e.time && <span className="muted">{fmtClock(e.time)}{e.ends ? `–${fmtClock(e.ends)}` : ''} </span>}
        <Link to={`/events/${e.event_id}`}>{e.title}</Link>
        {e.detail && <span className="muted"> at {e.detail}</span>}
        <span className="muted"> · {e.people === 1 ? '1 person' : `${e.people ?? 0} people`}</span></>
      break
    case 'message':
      body = <>{e.title} message to {person}{' '}
        <Link to="/drafts" className={`badge st-${e.status}`}>{STATUS_TEXT[e.status ?? ''] ?? e.status}</Link></>
      break
    case 'reminder':
      body = <>{person}: {e.title}
        {e.done ? <span className="badge">done</span> : e.overdue && <span className="badge warn">overdue</span>}</>
      break
    case 'reach_out':
      body = <><Link to="/reach-out">Reach out</Link> to {person}
        <span className={e.due_now ? 'warn-text small' : 'muted small'}> · {e.detail}</span></>
      break
  }
  return <li className={`cal-item k-${e.kind}${isQuiet(e) ? ' quiet' : ''}`}><span className="cal-dot" aria-hidden />
    <span>{body}</span></li>
}

function DayList({ day, events, today }: { day: string; events: CalendarEvent[]; today: string }) {
  return (
    <section className="card stack cal-day-list" aria-live="polite">
      <h2>{friendlyDay(day)}</h2>
      {events.length === 0 ? <p className="muted">Nothing that day.</p>
        : <ul className="plain stack">{events.map((e) => <Item key={eventKey(e)} e={e} today={today} />)}</ul>}
    </section>
  )
}

function loadHidden(): Set<CalendarKind> {
  try { return new Set(JSON.parse(localStorage.getItem(SHOWN_KEY) ?? '[]') as CalendarKind[]) } catch { return new Set() }
}

// ---------- the page ----------

export default function Calendar() {
  useContext(PrefsContext)  // redraw when settings change (week start, date format)
  const [params, setParams] = useSearchParams()
  const today = todayIso()
  const view = params.get('view') === 'week' ? 'week' : 'month'
  const anchor = isDay(params.get('day')) ? params.get('day')! : today
  const mondayFirst = prefs().week_start === 'monday'
  const { start, end } = useMemo(() => range(view, anchor, mondayFirst), [view, anchor, mondayFirst])

  const [data, setData] = useState<CalendarResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [hidden, setHidden] = useState<Set<CalendarKind>>(loadHidden)

  const load = useCallback(async () => {
    try {
      setData(await get<CalendarResponse>(`/calendar?start=${start}&end=${end}`))
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load')
    }
  }, [start, end])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const go = (changes: Record<string, string>) => setParams({ view, day: anchor, ...changes }, { replace: true })
  const step = (n: number) => go({ day: view === 'week' ? addDays(anchor, 7 * n) : addMonths(anchor, n) })

  function toggle(kind: CalendarKind) {
    const next = new Set(hidden)
    if (next.has(kind)) next.delete(kind); else next.add(kind)
    setHidden(next)
    try { localStorage.setItem(SHOWN_KEY, JSON.stringify([...next])) } catch { /* storage off */ }
  }

  const byDay = useMemo(() => {
    const out = new Map<string, CalendarEvent[]>()
    for (const e of data?.events ?? []) {
      if (hidden.has(e.kind)) continue
      out.set(e.day, [...(out.get(e.day) ?? []), e])
    }
    return out
  }, [data, hidden])

  const days = daysBetween(start, end)
  const headers = days.slice(0, 7).map((d) => toDate(d).toLocaleDateString(undefined, { weekday: 'short' }))
  const month = anchor.slice(0, 7)
  const title = view === 'month'
    ? toDate(anchor).toLocaleDateString(undefined, { month: 'long', year: 'numeric' })
    : `${fmtDay(start, start.slice(0, 4) !== end.slice(0, 4))} – ${fmtDay(end)}`
  const selected = anchor >= start && anchor <= end ? anchor : start
  const shownCount = [...byDay.values()].reduce((n, list) => n + list.length, 0)

  return (
    <main className="page page-wide calendar">
      <div className="cal-bar">
        <div className="cal-nav">
          <button className="cal-step" onClick={() => step(-1)} aria-label={view === 'month' ? 'Previous month' : 'Previous week'}>‹</button>
          <h1 className="cal-title">{title}</h1>
          <button className="cal-step" onClick={() => step(1)} aria-label={view === 'month' ? 'Next month' : 'Next week'}>›</button>
          <button onClick={() => go({ day: today })} disabled={anchor === today}>Today</button>
        </div>
        <div className="seg" role="group" aria-label="View">
          {(['month', 'week'] as const).map((v) => (
            <button key={v} type="button" aria-pressed={view === v} className={view === v ? 'on' : ''}
              onClick={() => go({ view: v })}>{v === 'month' ? 'Month' : 'Week'}</button>
          ))}
        </div>
      </div>
      <p className="muted small cal-intro">Birthdays and other dates, holidays, events, messages going out, reminders,
        and who’s due a message. Click a day to see everything on it, or click an item to open it.</p>
      {error && <p className="error">{error}</p>}

      <fieldset className="cal-filters plain-fieldset">
        <legend className="sr-only">Show</legend>
        {KINDS.map(({ kind, label }) => (
          <label key={kind} className={`check cal-filter k-${kind}${hidden.has(kind) ? ' off' : ''}`}>
            <input type="checkbox" checked={!hidden.has(kind)} onChange={() => toggle(kind)} />
            <span className="cal-dot" aria-hidden />{label}
          </label>
        ))}
      </fieldset>

      <div className="cal-layout">
      <div className={`cal-grid cal-${view}`} role="grid" aria-label={title}>
        <div className="cal-row cal-head" role="row">
          {headers.map((h) => <div key={h} role="columnheader" className="cal-weekday">{h}</div>)}
        </div>
        {Array.from({ length: days.length / 7 }, (_, w) => days.slice(w * 7, w * 7 + 7)).map((week) => (
          <div className="cal-row" role="row" key={week[0]}>
            {week.map((d) => {
              const list = byDay.get(d) ?? []
              const classes = ['cal-cell', d === today && 'today', d === selected && 'selected',
                view === 'month' && !d.startsWith(month) && 'outside'].filter(Boolean).join(' ')
              // The cell selects its day; each chip opens its own page.
              return (
                <div key={d} role="gridcell" className={classes} aria-selected={d === selected}
                  onClick={() => go({ day: d })}>
                  <button type="button" className="cal-num"
                    aria-label={`${friendlyDay(d)}: ${list.length === 0 ? 'nothing' : `${list.length} item${list.length === 1 ? '' : 's'}`}`}
                    onClick={(ev) => { ev.stopPropagation(); go({ day: d }) }}>
                    {view === 'week' ? fmtDay(d, false) : toDate(d).getDate()}
                  </button>
                  <span className="cal-chips">
                    {list.map((e) => {
                      const cls = `cal-chip k-${e.kind}${isQuiet(e) ? ' quiet' : ''}`
                      const text = chipText(e)
                      const href = chipHref(e)
                      return href
                        ? <Link key={eventKey(e)} to={href} className={cls} title={text}
                          onClick={(ev) => ev.stopPropagation()}><span className="cal-dot" aria-hidden />{text}</Link>
                        : <span key={eventKey(e)} className={cls} title={text}><span className="cal-dot" aria-hidden />{text}</span>
                    })}
                  </span>
                </div>
              )
            })}
          </div>
        ))}
      </div>
      <DayList day={selected} events={byDay.get(selected) ?? []} today={data?.today ?? today} />
      </div>
      {data && shownCount === 0 && <p className="muted small">Nothing on these days{hidden.size ? ' (some kinds are hidden)' : ''}.</p>}
    </main>
  )
}
