import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import PeopleChooser from '../components/PeopleChooser.tsx'
import Pager from '../components/Pager.tsx'
import { DEFAULT_FOLLOW_UP, eventWhen, localToday } from '../eventsShared.ts'
import FollowUpField from '../components/FollowUpField.tsx'
import type { Contact, EventRow } from '../types.ts'
import { useAction } from '../useAction.ts'
import { usePaged } from '../usePaged.ts'

function names(e: EventRow): string {
  if (e.names.length === 0) return 'nobody added yet'
  const shown = e.names.slice(0, 3).join(', ')
  return e.names.length > 3 ? `${shown} and ${e.names.length - 3} more` : shown
}

/** Every event, newest first: what, when, where and who's going or was there. */
export default function Events() {
  const [rows, setRows] = useState<EventRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [q, setQ] = useState('')

  useEffect(() => {
    get<EventRow[]>('/events').then(setRows)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load events'))
  }, [])

  const shown = useMemo(() => {
    const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean)
    return (rows ?? []).filter((e) => words.every((w) =>
      [e.name, e.place ?? '', e.notes ?? '', ...e.names].join(' ').toLowerCase().includes(w)))
  }, [rows, q])
  const paged = usePaged(shown, 'events', q)

  return (
    <main className="page">
      <div className="page-head">
        <h1>Events</h1>
        <div className="actions">
          <Link to="/events/import" className="button-link">Import from Calendar</Link>
          <button className="primary" onClick={() => setAdding((v) => !v)}>{adding ? 'Cancel' : 'New event'}</button>
        </div>
      </div>
      <p className="muted small">
        Parties, dinners, weddings: who’s going, who was there and who you met. Being at one with someone counts
        as being in touch, it shows on their timeline and the calendar, and a message after can be drafted for
        everyone the next day.
      </p>
      {adding && <NewEvent />}
      {error && <p className="error">{error}</p>}
      {rows === null && !error && <p className="muted">Loading…</p>}
      {rows?.length === 0 && <p className="muted empty">No events yet.</p>}
      {rows && rows.length > 0 && (
        <div className="field toolbar">
          <label htmlFor="ev-search">Search</label>
          <input id="ev-search" type="search" value={q} onChange={(e) => setQ(e.target.value)}
            placeholder="A name, a place, someone who was there" />
        </div>
      )}
      {rows && rows.length > 0 && shown.length === 0 && <p className="muted">No events match.</p>}
      <ul className="contact-list">
        {paged.rows.map((e) => (
          <li key={e.id}>
            <Link to={`/events/${e.id}`} className="card contact-row">
              <div>
                <strong>{e.name}</strong> <span className="id-chip" title="Its id, for crm commands">#{e.id}</span>
                <div className="muted small">{e.upcoming && e.names.length ? 'Going: ' : ''}{names(e)}</div>
              </div>
              <div className="row-meta small">
                {e.upcoming && <span className="badge">coming up</span>}
                {e.met > 0 && <span className="badge">{e.upcoming ? 'meeting' : 'met'} {e.met}</span>}
                {e.has_follow_up && <span className="badge" title="A message after it is drafted the next day">✉ after</span>}
                <span className="muted">{eventWhen(e)}{e.place ? ` · ${e.place}` : ''}</span>
              </div>
            </Link>
          </li>
        ))}
      </ul>
      <Pager paged={paged} noun="events" />
    </main>
  )
}

function NewEvent() {
  const navigate = useNavigate()
  const { run, busy, error } = useAction()
  const [name, setName] = useState('')
  const [day, setDay] = useState(localToday)
  const [starts, setStarts] = useState('')
  const [ends, setEnds] = useState('')
  const [place, setPlace] = useState('')
  const [notes, setNotes] = useState('')
  const [after, setAfter] = useState(false)
  const [followUp, setFollowUp] = useState(DEFAULT_FOLLOW_UP)
  const [contacts, setContacts] = useState<Contact[]>([])
  const [picked, setPicked] = useState<number[]>([])
  useEffect(() => { get<Contact[]>('/contacts').then(setContacts).catch(() => {}) }, [])

  const upcoming = day > localToday()

  async function submit(e: FormEvent) {
    e.preventDefault()
    const r = await run(() => post<{ id: number }>('/events', {
      name: name.trim(), day, starts_at: starts || null, ends_at: (starts && ends) || null, place: place || null,
      notes: notes || null, follow_up: after ? followUp : null, contact_ids: picked }))
    if (r) navigate(`/events/${r.id}`)
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="ne-name">What</label>
          <input id="ne-name" required value={name} onChange={(e) => setName(e.target.value)}
            placeholder="Jo’s birthday party" />
        </div>
        <div className="field">
          <label htmlFor="ne-day">Day</label>
          <input id="ne-day" type="date" required value={day} onChange={(e) => setDay(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ne-starts">Starts (optional)</label>
          <input id="ne-starts" type="time" value={starts} onChange={(e) => setStarts(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ne-ends">Ends</label>
          <input id="ne-ends" type="time" value={ends} disabled={!starts} onChange={(e) => setEnds(e.target.value)} />
        </div>
      </div>
      <div className="field">
        <label htmlFor="ne-place">Where (optional)</label>
        <input id="ne-place" value={place} onChange={(e) => setPlace(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="ne-notes">Notes (optional)</label>
        <textarea id="ne-notes" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      <PeopleChooser contacts={contacts.filter((c) => !c.is_me && c.kind === 'person')} picked={picked}
        onChange={setPicked} listKey="event-new"
        caption={upcoming ? 'Who’s going (you can add more, and mark who you’ll be meeting, next)'
          : 'Who was there (you can add more, and mark who you met, next)'} />
      <label className="check">
        <input type="checkbox" checked={after} onChange={(e) => setAfter(e.target.checked)} />
        Draft a message for everyone there the day after
      </label>
      {after && <FollowUpField value={followUp} onChange={setFollowUp} id="ne-follow" />}
      {error && <p className="error">{error}</p>}
      <div className="actions">
        <button className="primary" disabled={busy || !name.trim() || !day}>
          {picked.length ? `Add with ${picked.length} ${picked.length === 1 ? 'person' : 'people'}` : 'Add'}</button>
      </div>
    </form>
  )
}
