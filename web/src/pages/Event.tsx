import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError, del, get, patch, post } from '../api.ts'
import PeopleChooser from '../components/PeopleChooser.tsx'
import { fmtDay } from '../prefs.ts'
import type { Contact, EventDetail, EventPerson, EventTagResult } from '../types.ts'
import { useAction } from '../useAction.ts'
import FollowUpField from '../components/FollowUpField.tsx'
import { DEFAULT_FOLLOW_UP, eventWhen, localToday } from '../eventsShared.ts'
import TagPicker from '../components/TagPicker.tsx'
import { useLabelNames, useTagNames } from '../tagNames.ts'

/** One event: what, when, where, notes, who's going or was there (who you met, a line
 *  each), and the message after it. */
export default function EventPage() {
  const id = Number(useParams().id)
  const navigate = useNavigate()
  const [ev, setEv] = useState<EventDetail | null>(null)
  const [contacts, setContacts] = useState<Contact[]>([])
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const [adding, setAdding] = useState(false)
  const [tagging, setTagging] = useState(false)
  const [picked, setPicked] = useState<number[]>([])
  const [metThem, setMetThem] = useState(false)
  const [dropping, setDropping] = useState<number[]>([])
  const act = useAction()

  const load = useCallback(async () => {
    try {
      const [e, cs] = await Promise.all([get<EventDetail>(`/events/${id}`), get<Contact[]>('/contacts')])
      setEv(e); setContacts(cs); setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load this event')
    }
  }, [id])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const changed = (m: string | null) => { setFlash(m); void load() }

  async function addPeople(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => post<{ added: number }>(`/events/${id}/people`, { contact_ids: picked, met: metThem }))
    if (r) { setPicked([]); setMetThem(false); setAdding(false); changed(`Added ${r.added}.`) }
  }

  async function removeTicked() {
    const n = dropping.length
    if (!window.confirm(`Take ${n} ${n === 1 ? 'person' : 'people'} off this event? Their message after it is `
      + 'dropped if it hasn’t gone out.')) return
    const r = await act.run(() => post<{ removed: number }>(`/events/${id}/people/remove`, { contact_ids: dropping }))
    if (r) { setDropping([]); changed(`Took ${r.removed} off.`) }
  }

  async function remove() {
    if (!window.confirm(`Delete ${ev?.name}? Its messages after that haven’t gone out are dropped; the people `
      + 'stay in your contacts.')) return
    const r = await act.run(() => del(`/events/${id}`))
    if (r) navigate('/events')
  }

  if (error && !ev) return <main className="page"><p className="error">{error}</p><Link to="/events">All events</Link></main>
  if (!ev) return <main className="page"><p className="muted">Loading…</p></main>

  const there = new Set(ev.people.map((p) => p.id))
  const met = ev.people.filter((p) => p.met).length
  const going = ev.upcoming
  const metWord = going ? 'meeting' : 'met'

  return (
    <main className="page">
      <p className="small"><Link to="/events">← All events</Link></p>
      <div className="page-head">
        <div>
          <h1>{ev.name} <span className="id-chip" title="Its id, for crm commands">#{ev.id}</span></h1>
          <p className="muted">{eventWhen(ev)}{ev.place ? ` · ${ev.place}` : ''}{going ? ' · coming up' : ''}</p>
          {(ev.labels ?? []).length > 0 && (
            <p className="event-labels" aria-label="Labels">
              {(ev.labels ?? []).map((l) => <span key={l} className="badge label-badge">{l}</span>)}
            </p>
          )}
        </div>
        <div className="actions">
          <button onClick={() => setEditing((v) => !v)}>{editing ? 'Cancel' : 'Edit'}</button>
          <button className="danger-quiet" disabled={act.busy} onClick={remove}>Delete</button>
        </div>
      </div>
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      <div className="stack">
        {editing && <EditEvent ev={ev} onSaved={() => { setEditing(false); changed('Saved.') }} />}
        {!editing && ev.notes && (
          <section className="card stack" aria-label="Description">
            <h2>Description</h2>
            <p className="pre-wrap">{ev.notes}</p>
          </section>
        )}

        <section className="card stack">
          <div className="section-head">
            <h2>{going ? 'Who’s going' : 'Who was there'} ({ev.people.length}{met ? `, ${metWord} ${met}` : ''})</h2>
            <div className="actions">
              {ev.people.some((p) => !p.is_me) && (
                <button onClick={() => { setTagging((v) => !v); setAdding(false) }}>
                  {tagging ? 'Cancel' : 'Tag everyone'}</button>
              )}
              <button onClick={() => { setAdding((v) => !v); setTagging(false) }}>{adding ? 'Cancel' : 'Add people'}</button>
            </div>
          </div>
          {tagging && <TagEveryone ev={ev} onDone={(m) => { setTagging(false); changed(m) }} />}
          {adding && (
            <form className="stack edit-box" onSubmit={addPeople}>
              <PeopleChooser contacts={contacts.filter((c) => !there.has(c.id) && !c.is_me && c.kind === 'person')}
                picked={picked} onChange={setPicked} listKey="event-add"
                caption={going ? 'Everyone not going yet (pick a Tag to add everyone with it)'
                  : 'Everyone not at this event yet (pick a Tag to add everyone with it)'} />
              <label className="check">
                <input type="checkbox" checked={metThem} onChange={(e) => setMetThem(e.target.checked)} />
                {going ? 'I’ll be meeting them there (the first time)' : 'I met them here (the first time)'}
              </label>
              <div className="actions"><button className="primary" disabled={act.busy || picked.length === 0}>
                {picked.length ? `Add ${picked.length}` : 'Tick the people to add'}</button></div>
            </form>
          )}
          {ev.people.length === 0 && <p className="muted">Nobody yet.</p>}
          {ev.people.length > 0 && (
            <div className="actions small">
              <button className="link" disabled={dropping.length === ev.people.length}
                onClick={() => setDropping(ev.people.map((p) => p.id))}>Tick everyone</button>
              <button className="link" disabled={dropping.length === 0} onClick={() => setDropping([])}>Tick no one</button>
              {dropping.length > 0 && (
                <button className="danger-quiet" disabled={act.busy} onClick={removeTicked}>
                  Take {dropping.length} off</button>
              )}
            </div>
          )}
          <ul className="plain event-people">
            {ev.people.map((p) => (
              <Person key={p.id} eventId={id} p={p} going={going} ticked={dropping.includes(p.id)}
                onTick={(on) => setDropping(on ? [...dropping, p.id] : dropping.filter((i) => i !== p.id))}
                onChanged={() => changed(null)} />
            ))}
          </ul>
        </section>

        <FollowUp ev={ev} onChanged={changed} />
      </div>
    </main>
  )
}

const STATUS_WORDS: Record<string, string> = {
  draft: 'message drafted', approved: 'message approved', sent: 'message sent', skipped: 'message skipped',
  failed: 'message failed', unknown: 'message: check it',
}

function Person({ eventId, p, going, ticked, onTick, onChanged }: {
  eventId: number; p: EventPerson; going: boolean; ticked: boolean; onTick: (on: boolean) => void
  onChanged: () => void
}) {
  const [noting, setNoting] = useState(false)
  const [note, setNote] = useState(p.note ?? '')
  const act = useAction()

  async function save(body: { met?: boolean; note?: string }) {
    const r = await act.run(() => patch(`/events/${eventId}/people/${p.id}`, body))
    if (r) { setNoting(false); onChanged() }
  }

  return (
    <li className="event-person">
      <div className="meta">
        <input type="checkbox" aria-label={`Tick ${p.name} to take off`} checked={ticked}
          onChange={(e) => onTick(e.target.checked)} />
        <Link to={`/contacts/${p.id}?tab=timeline`}>{p.name}</Link>
        <label className="check small">
          <input type="checkbox" checked={Boolean(p.met)} disabled={act.busy}
            onChange={(e) => void save({ met: e.target.checked })} />
          {going ? 'Meeting them there' : 'Met here'}
        </label>
        {p.status && <Link to="/drafts" className={`badge st-${p.status}`}>{STATUS_WORDS[p.status] ?? p.status}</Link>}
        {!noting && <button className="link small" onClick={() => { setNote(p.note ?? ''); setNoting(true) }}>
          {p.note ? 'Edit note' : 'Add a note'}</button>}
      </div>
      {noting ? (
        <form className="filters" onSubmit={(e) => { e.preventDefault(); void save({ note }) }}>
          <div className="field grow">
            <label htmlFor={`note-${p.id}`}>About {p.name} {going ? 'and this event' : 'here'}</label>
            <input id={`note-${p.id}`} value={note} maxLength={500} autoFocus onChange={(e) => setNote(e.target.value)}
              placeholder={going ? 'bringing the cake' : 'talked about her new job'} />
          </div>
          <button className="primary" disabled={act.busy}>Save</button>
          <button type="button" onClick={() => setNoting(false)}>Cancel</button>
        </form>
      ) : p.note && <div className="muted small event-note">{p.note}</div>}
      {act.error && <p className="error">{act.error}</p>}
    </li>
  )
}

/** The message after it: drafted for everyone there the day after, to approve in Drafts. */
function FollowUp({ ev, onChanged }: { ev: EventDetail; onChanged: (m: string | null) => void }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(ev.follow_up ?? DEFAULT_FOLLOW_UP)
  const act = useAction()
  const over = ev.day < localToday()
  const drafted = ev.people.filter((p) => p.outbox_id).length
  const waiting = ev.people.filter((p) => !p.outbox_id && !p.is_me).length

  async function save(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => patch(`/events/${ev.id}`, { follow_up: text }))
    if (r) { setEditing(false); onChanged('Saved.') }
  }

  async function turnOff() {
    if (drafted && !window.confirm('Remove the message after? Drafts of it that haven’t gone out are dropped.')) return
    const r = await act.run(() => patch(`/events/${ev.id}`, { follow_up: '' }))
    if (r) onChanged('No message after.')
  }

  async function draftNow() {
    const r = await act.run(() => post<{ drafted: number }>(`/events/${ev.id}/follow-ups`))
    if (r) onChanged(r.drafted ? `Drafted ${r.drafted}: approve them in Drafts.` : 'Everyone there already has one.')
  }

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>Message after</h2>
        {!editing && (
          <div className="actions">
            <button onClick={() => { setText(ev.follow_up ?? DEFAULT_FOLLOW_UP); setEditing(true) }}>
              {ev.follow_up ? 'Edit' : 'Add one'}</button>
            {ev.follow_up && <button className="danger-quiet" disabled={act.busy} onClick={turnOff}>Remove</button>}
          </div>
        )}
      </div>
      {editing ? (
        <form className="stack" onSubmit={save}>
          <FollowUpField value={text} onChange={setText} id="ev-follow" />
          <div className="actions">
            <button className="primary" disabled={act.busy || !text.trim()}>Save</button>
            <button type="button" onClick={() => setEditing(false)}>Cancel</button>
          </div>
        </form>
      ) : ev.follow_up ? (
        <>
          <p className="pre-wrap">{ev.follow_up}</p>
          <p className="muted small">
            {over
              ? <>Drafted for {drafted} {drafted === 1 ? 'person' : 'people'}; approve them in <Link to="/drafts">Drafts</Link>.</>
              : <>Drafted for everyone there on {fmtDay(ev.follow_up_on)} (by the daily run), to approve in Drafts.</>}
          </p>
          {over && waiting > 0 && (
            <div className="actions">
              <button disabled={act.busy} onClick={draftNow}>Draft {waiting} now</button>
            </div>
          )}
        </>
      ) : (
        <p className="muted">None. Add one to draft a thank-you or “so good to see you” for everyone there the day after.</p>
      )}
      {act.error && <p className="error">{act.error}</p>}
    </section>
  )
}

function EditEvent({ ev, onSaved }: { ev: EventDetail; onSaved: () => void }) {
  const [name, setName] = useState(ev.name)
  const [day, setDay] = useState(ev.day)
  const [starts, setStarts] = useState(ev.starts_at ?? '')
  const [ends, setEnds] = useState(ev.ends_at ?? '')
  const [place, setPlace] = useState(ev.place ?? '')
  const [notes, setNotes] = useState(ev.notes ?? '')
  const [labels, setLabels] = useState<string[]>(ev.labels ?? [])
  const labelNames = useLabelNames()
  const act = useAction()

  async function submit(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => patch(`/events/${ev.id}`,
      { name, day, place, notes, starts_at: starts, ends_at: starts ? ends : '', labels }))
    if (r) onSaved()
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="ee-name">What</label>
          <input id="ee-name" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ee-day">Day</label>
          <input id="ee-day" type="date" required value={day} onChange={(e) => setDay(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ee-starts">Starts</label>
          <input id="ee-starts" type="time" value={starts} onChange={(e) => setStarts(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ee-ends">Ends</label>
          <input id="ee-ends" type="time" value={ends} disabled={!starts} onChange={(e) => setEnds(e.target.value)} />
        </div>
      </div>
      <div className="field">
        <label htmlFor="ee-place">Where</label>
        <input id="ee-place" value={place} onChange={(e) => setPlace(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="ee-notes">Description</label>
        <textarea id="ee-notes" rows={3} value={notes} placeholder="What it was, who else was there, what you talked about"
          onChange={(e) => setNotes(e.target.value)} />
      </div>
      <TagPicker label="Labels (Work, Family…, to find it by; not contact tags)" value={labels} onChange={setLabels}
        options={labelNames} noun="label" />
      {act.error && <p className="error">{act.error}</p>}
      <div className="actions"><button className="primary" disabled={act.busy}>Save</button></div>
    </form>
  )
}

/** Give everyone at the event (or only those you met there) a contact tag, so the crowd
 *  from a conference becomes one you can message and keep up with. */
function TagEveryone({ ev, onDone }: { ev: EventDetail; onDone: (m: string) => void }) {
  const tagNames = useTagNames()
  const [tag, setTag] = useState(ev.name)
  const [metOnly, setMetOnly] = useState(false)
  const act = useAction()
  const others = ev.people.filter((p) => !p.is_me)
  const count = metOnly ? others.filter((p) => p.met).length : others.length
  const metWord = ev.upcoming ? 'I’ll be meeting there' : 'I met here'

  async function submit(e: FormEvent) {
    e.preventDefault()
    const name = tag.trim()
    const r = await act.run(() => post<EventTagResult>(`/events/${ev.id}/tag`, { tag: name, met_only: metOnly }))
    if (!r) return
    const had = r.already ? ` (${r.already} had it already)` : ''
    const holidays = r.added ? ` The holidays it gives reach them too (${r.added}).` : ''
    onDone(`Tagged ${r.tagged} ${name}${had}.${holidays}`)
  }

  return (
    <form className="stack edit-box" onSubmit={submit}>
      <p className="muted small">Gives them a contact tag (made if new), so you can message them together, set how often
        to reach out, or give them a holiday. You’re left out.</p>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="ev-tag-name">Tag</label>
          <input id="ev-tag-name" required list="ev-tag-names" value={tag} maxLength={80}
            onChange={(e) => setTag(e.target.value)} />
          <datalist id="ev-tag-names">{tagNames.map((t) => <option key={t} value={t} />)}</datalist>
        </div>
      </div>
      <label className="check">
        <input type="checkbox" checked={metOnly} onChange={(e) => setMetOnly(e.target.checked)} />
        Only the people {metWord}
      </label>
      {act.error && <p className="error">{act.error}</p>}
      <div className="actions">
        <button className="primary" disabled={act.busy || !tag.trim() || count === 0}>
          {count === 0 ? 'Nobody to tag' : `Tag ${count} ${count === 1 ? 'person' : 'people'}`}</button>
      </div>
    </form>
  )
}
