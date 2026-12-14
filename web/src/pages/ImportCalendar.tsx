import { useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { post } from '../api.ts'
import Pager from '../components/Pager.tsx'
import { eventWhen, localToday } from '../eventsShared.ts'
import type { CalendarItem } from '../types.ts'
import { useAction } from '../useAction.ts'
import { usePaged } from '../usePaged.ts'

const HIDDEN = 'calendar-import:hidden'   // calendars you unticked, remembered on this browser

function shift(day: string, days: number): string {
  const [y, m, d] = day.split('-').map(Number)
  const t = new Date(y, m - 1, d + days)
  return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')}`
}

function savedHidden(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(HIDDEN) ?? '[]')
    return Array.isArray(v) ? v.filter((x) => typeof x === 'string') : []
  } catch { return [] }
}

/** Bring events in from this Mac's Calendar app: look first, tick what to add. */
export default function ImportCalendar() {
  const today = localToday()
  const [start, setStart] = useState(() => shift(today, -30))
  const [end, setEnd] = useState(() => shift(today, 30))
  const [items, setItems] = useState<CalendarItem[] | null>(null)
  const [calendars, setCalendars] = useState<string[]>([])
  const [hidden, setHidden] = useState<string[]>(savedHidden)
  const [showIn, setShowIn] = useState(false)
  const [q, setQ] = useState('')
  const [picked, setPicked] = useState<string[]>([])
  const [flash, setFlash] = useState<string | null>(null)
  const reading = useAction()
  const importing = useAction()

  async function look(e: FormEvent) {
    e.preventDefault()
    setFlash(null)
    const r = await reading.run(() => post<{ items: CalendarItem[]; calendars: string[] }>(
      '/events/calendar/preview', { start, end }))
    if (r) { setItems(r.items); setCalendars(r.calendars); setPicked([]) }
  }

  function toggleCalendar(name: string) {
    const next = hidden.includes(name) ? hidden.filter((c) => c !== name) : [...hidden, name]
    setHidden(next)
    try { localStorage.setItem(HIDDEN, JSON.stringify(next)) } catch { /* storage off */ }
  }

  const shown = useMemo(() => {
    const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean)
    return (items ?? []).filter((x) => (showIn || !x.event_id) && !hidden.includes(x.calendar ?? '')
      && words.every((w) => [x.title, x.place ?? '', ...x.people.map((p) => p.name), ...x.other_names]
        .join(' ').toLowerCase().includes(w)))
  }, [items, hidden, showIn, q])
  const paged = usePaged(shown, 'calendar-import', `${hidden.join()}|${showIn}|${q}`)
  const pickable = shown.filter((x) => !x.event_id)

  async function bringIn() {
    const chosen = (items ?? []).filter((x) => picked.includes(x.key))
    const r = await importing.run(() => post<{ added: number; skipped: number; by_key: Record<string, number> }>(
      '/events/calendar/import', { items: chosen }))
    if (!r) return
    setItems((items ?? []).map((x) => (r.by_key[x.key] ? { ...x, event_id: r.by_key[x.key] } : x)))
    setPicked([])
    setFlash(`Imported ${r.added} event${r.added === 1 ? '' : 's'}${r.skipped ? ` (${r.skipped} were in already)` : ''}.`)
  }

  return (
    <main className="page">
      <p className="small"><Link to="/events">← All events</Link></p>
      <h1>Import from Calendar</h1>
      <p className="muted small">
        Reads the events in this Mac’s Calendar app that start between two days: only the title, times, location,
        calendar and attendees, never notes. Nothing is added until you pick, and one already imported is never
        added twice. Attendees who are your contacts (by email, or the only contact with that name) are added to it;
        add anyone else on the event’s page afterwards. macOS asks once to let Carmen use Calendar.
      </p>
      <form className="card filters" onSubmit={look}>
        <div className="field">
          <label htmlFor="ci-from">From</label>
          <input id="ci-from" type="date" required value={start} onChange={(e) => setStart(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ci-to">To</label>
          <input id="ci-to" type="date" required value={end} onChange={(e) => setEnd(e.target.value)} />
        </div>
        <button className="primary" disabled={reading.busy}>{reading.busy ? 'Reading Calendar…' : 'Look in Calendar'}</button>
        {reading.busy && <span className="muted small">This takes about half a minute for two months.</span>}
      </form>
      {reading.error && <p className="error">{reading.error}</p>}
      {flash && <p className="ok" role="status">{flash} <Link to="/events">See events</Link></p>}

      {items && (
        <section className="card stack section-gap">
          <div className="section-head">
            <h2>{items.length} event{items.length === 1 ? '' : 's'} in Calendar</h2>
            <span className="muted small">{items.filter((x) => x.event_id).length} in Carmen already</span>
          </div>
          {calendars.length > 1 && (
            <div className="tl-filters" role="group" aria-label="Calendars">
              {calendars.map((c) => {
                const on = !hidden.includes(c)
                return (
                  <button key={c} type="button" className={`tl-filter${on ? ' on' : ''}`} aria-pressed={on}
                    onClick={() => toggleCalendar(c)}>
                    {c} <span className="muted">{items.filter((x) => x.calendar === c).length}</span>
                  </button>
                )
              })}
            </div>
          )}
          <div className="filters">
            <div className="field grow">
              <label htmlFor="ci-search">Search</label>
              <input id="ci-search" type="search" value={q} onChange={(e) => setQ(e.target.value)}
                placeholder="A title, place or attendee" onKeyDown={(e) => { if (e.key === 'Enter') e.preventDefault() }} />
            </div>
            <label className="check">
              <input type="checkbox" checked={showIn} onChange={(e) => setShowIn(e.target.checked)} />
              Show ones already in
            </label>
          </div>
          <div className="actions small">
            <button type="button" className="link" disabled={pickable.length === 0}
              onClick={() => setPicked([...new Set([...picked, ...pickable.map((x) => x.key)])])}>Select all shown</button>
            <button type="button" className="link" disabled={picked.length === 0} onClick={() => setPicked([])}>Select none</button>
            <span className="muted">{picked.length} picked</span>
          </div>
          {shown.length === 0 ? <p className="muted">Nothing to show{hidden.length ? ' (some calendars are off)' : ''}.</p> : (
            <ul className="plain event-people">
              {paged.rows.map((x) => (
                <li key={x.key} className="event-person">
                  <label className="check cal-row">
                    <input type="checkbox" disabled={Boolean(x.event_id)} checked={picked.includes(x.key)}
                      onChange={(e) => setPicked(e.target.checked ? [...picked, x.key] : picked.filter((k) => k !== x.key))} />
                    <span>
                      <strong>{x.title}</strong>{' '}
                      <span className="muted small">
                        {eventWhen({ day: x.day, starts_at: x.starts_at, ends_at: x.ends_at })}
                        {x.all_day ? ' (all day)' : ''}{x.place ? ` · ${x.place}` : ''}
                      </span>
                      {x.calendar && <span className="badge">{x.calendar}</span>}
                      {x.event_id ? <Link to={`/events/${x.event_id}`} className="badge">in Carmen</Link> : null}
                    </span>
                  </label>
                  {(x.people.length > 0 || x.others > 0) && (
                    <div className="small event-note">
                      {x.people.length > 0 && <>With {x.people.map((p, i) => (
                        <span key={p.id}>{i ? ', ' : ''}<Link to={`/contacts/${p.id}`}>{p.name}</Link></span>))}</>}
                      {x.others > 0 && <span className="muted">{x.people.length ? ' · ' : ''}not in contacts:{' '}
                        {x.other_names.join(', ')}{x.others > x.other_names.length ? '…' : ''}</span>}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
          <Pager paged={paged} noun="events" />
          {importing.error && <p className="error">{importing.error}</p>}
          <div className="actions">
            <button className="primary" disabled={importing.busy || picked.length === 0} onClick={bringIn}>
              {picked.length ? `Import ${picked.length}` : 'Tick the events to import'}</button>
          </div>
        </section>
      )}
    </main>
  )
}
