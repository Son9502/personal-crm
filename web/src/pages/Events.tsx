import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import Avatar from '../components/Avatar.tsx'
import PeopleChooser from '../components/PeopleChooser.tsx'
import Pager from '../components/Pager.tsx'
import { DEFAULT_FOLLOW_UP, eventWhen, localToday } from '../eventsShared.ts'
import FollowUpField from '../components/FollowUpField.tsx'
import TagPicker from '../components/TagPicker.tsx'
import { useLabelNames } from '../tagNames.ts'
import type { Contact, EventRow } from '../types.ts'
import { useAction } from '../useAction.ts'
import { usePaged } from '../usePaged.ts'

function who(e: EventRow): string {
  if (e.names.length === 0) return 'nobody added yet'
  const first = e.names.map((n) => n.split(' ')[0])
  if (first.length <= 2) return `with ${first.join(' and ')}`
  return `with ${first.slice(0, 2).join(', ')} and ${first.length - 2} more`
}

/** The day as a little calendar page: "DEC" over "16". */
function DayBadge({ day }: { day: string }) {
  const [y, m, d] = day.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  return (
    <span className="day-badge" aria-hidden="true">
      <span className="day-badge-mon">{date.toLocaleDateString(undefined, { month: 'short' })}</span>
      <span className="day-badge-day">{d}</span>
    </span>
  )
}

type When = 'upcoming' | 'past'

/** Events as cards: coming up (soonest first) or past (newest first), with a few faces. */
export default function Events() {
  const [rows, setRows] = useState<EventRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [q, setQ] = useState('')
  const [label, setLabel] = useState('')
  const [when, setWhen] = useState<When | null>(null)     // null: coming up if there are any, else past

  useEffect(() => {
    get<EventRow[]>('/events').then(setRows)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load events'))
  }, [])

  const upcomingCount = (rows ?? []).filter((e) => e.upcoming).length
  const tab: When = when ?? (upcomingCount > 0 ? 'upcoming' : 'past')
  const labels = useMemo(() => [...new Set((rows ?? []).flatMap((e) => e.labels ?? []))]
    .sort((a, b) => a.localeCompare(b)), [rows])
  const shown = useMemo(() => {
    const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean)
    const list = (rows ?? []).filter((e) => (tab === 'upcoming') === e.upcoming
      && (!label || (e.labels ?? []).includes(label)) && words.every((w) =>
      [e.name, e.place ?? '', e.notes ?? '', ...(e.labels ?? []), ...e.names].join(' ').toLowerCase().includes(w)))
    return tab === 'upcoming' ? list.reverse() : list    // the API gives newest first
  }, [rows, q, tab, label])
  const paged = usePaged(shown, 'events', `${q}|${tab}|${label}`)

  return (
    <main className="page page-wide">
      <div className="page-head">
        <div>
          <h1>Events</h1>
          <p className="muted">Parties, dinners, weddings: who’s going, who was there and who you met.</p>
        </div>
        <div className="actions">
          <Link to="/events/import" className="button-link">Import from Calendar</Link>
          <button className="primary" onClick={() => setAdding((v) => !v)}>{adding ? 'Cancel' : 'New event'}</button>
        </div>
      </div>

      {adding && <NewEvent />}
      {error && <p className="error">{error}</p>}
      {rows === null && !error && <p className="muted">Loading…</p>}
      {rows?.length === 0 && <p className="muted empty">No events yet. Being at one with someone counts as being in
        touch, shows on their timeline and the calendar, and a message after can be drafted for everyone.</p>}
      {rows && rows.length > 0 && (
        <div className="filters toolbar">
          <div className="field">
            <span className="label" id="ev-when">Show</span>
            <div className="seg" role="group" aria-labelledby="ev-when">
              {([['upcoming', `Coming up (${upcomingCount})`], ['past', `Past (${rows.length - upcomingCount})`]] as const)
                .map(([k, label]) => <button key={k} type="button" aria-pressed={tab === k} className={tab === k ? 'on' : ''}
                  onClick={() => setWhen(k)}>{label}</button>)}
            </div>
          </div>
          {labels.length > 0 && (
            <div className="field">
              <label htmlFor="ev-label">Label</label>
              <select id="ev-label" value={label} onChange={(e) => setLabel(e.target.value)}>
                <option value="">Any label</option>
                {labels.map((l) => <option key={l} value={l}>{l}</option>)}
              </select>
            </div>
          )}
          <div className="field grow">
            <label htmlFor="ev-search">Search</label>
            <input id="ev-search" type="search" value={q} onChange={(e) => setQ(e.target.value)}
              placeholder="A name, a place, a label, someone who was there" />
          </div>
        </div>
      )}
      {rows && rows.length > 0 && shown.length === 0 && <p className="muted">{q || label ? 'No events match.'
        : tab === 'upcoming' ? 'Nothing coming up.' : 'No past events.'}</p>}
      <Pager paged={paged} noun="events" />
      <ul className="plain card-grid">
        {paged.rows.map((e) => (
          <li key={e.id}>
            <Link to={`/events/${e.id}`} className="card event-card">
              <DayBadge day={e.day} />
              <span className="event-card-main">
                <strong>{e.name}</strong>
                <span className="small muted">{eventWhen(e)}{e.place ? ` · ${e.place}` : ''}</span>
                {e.notes && <span className="small event-card-desc">{e.notes}</span>}
                <span className="event-card-who">
                  {/* faces is new: a server still running older code doesn't send it */}
                  {(e.faces ?? []).length > 0 && (
                    <span className="face-stack">
                      {(e.faces ?? []).map((f) => <Avatar key={f.id} id={f.id} name={f.name} photoId={f.photo_id} size={26} />)}
                    </span>
                  )}
                  <span className="small muted">{who(e)}</span>
                </span>
                <span className="event-card-badges">
                  {(e.labels ?? []).map((l) => <span key={l} className="badge label-badge">{l}</span>)}
                  {e.met > 0 && <span className="badge">{e.upcoming ? 'meeting' : 'met'} {e.met}</span>}
                  {e.has_follow_up && <span className="badge" title="A message after it is drafted the next day">✉ after</span>}
                </span>
              </span>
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
  const [labels, setLabels] = useState<string[]>([])
  const labelNames = useLabelNames()
  useEffect(() => { get<Contact[]>('/contacts').then(setContacts).catch(() => {}) }, [])

  const upcoming = day > localToday()

  async function submit(e: FormEvent) {
    e.preventDefault()
    const r = await run(() => post<{ id: number }>('/events', {
      name: name.trim(), day, starts_at: starts || null, ends_at: (starts && ends) || null, place: place || null,
      notes: notes || null, follow_up: after ? followUp : null, contact_ids: picked, labels }))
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
        <label htmlFor="ne-notes">Description (optional)</label>
        <textarea id="ne-notes" rows={2} value={notes} placeholder="What it was, who else was there, what you talked about"
          onChange={(e) => setNotes(e.target.value)} />
      </div>
      <TagPicker label="Labels (optional: Work, Family…, to find it by)" value={labels} onChange={setLabels}
        options={labelNames} noun="label" />
      <PeopleChooser contacts={contacts.filter((c) => !c.is_me && c.kind === 'person')} picked={picked}
        onChange={setPicked} listKey="event-new"
        caption={upcoming ? 'Who’s going (pick a Tag to add everyone with it; mark who you’ll be meeting next)'
          : 'Who was there (pick a Tag to add everyone with it; mark who you met next)'} />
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
