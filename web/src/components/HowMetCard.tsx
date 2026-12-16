import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { get, post, put } from '../api.ts'
import { personOptions } from '../connectionsShared.ts'
import { fmtDay } from '../prefs.ts'
import { sentenceOf } from '../howMet.ts'
import type { Contact, ContactDetail, EventRow, HowMet } from '../types.ts'
import { useAction } from '../useAction.ts'
import PersonSelect from './PersonSelect.tsx'

/** Where, when and through whom you met someone, with a way to make an event of it. */
export default function HowMetCard({ contact, onChanged }: { contact: ContactDetail; onChanged: (m: string) => void }) {
  const h = contact.how_met
  const first = contact.first ?? contact.name.split(' ')[0]
  const [editing, setEditing] = useState(false)
  const act = useAction()
  const known = h && (h.place || h.on || h.through || h.note || h.event)

  async function makeEvent() {
    const r = await act.run(() => post<{ id: number }>(`/contacts/${contact.id}/how-met/event`))
    if (r) onChanged(`Made an event of it: Met ${first}.`)
  }

  return (
    <section className="card stack" aria-label="How you met">
      <div className="section-head">
        <h2>How you met</h2>
        <button className="link small" onClick={() => setEditing((v) => !v)}>
          {editing ? 'Cancel' : known ? 'Change' : 'Add'}</button>
      </div>
      {editing ? (
        <HowMetForm contactId={contact.id} first={first} h={h}
          onSaved={(m) => { setEditing(false); onChanged(m) }} />
      ) : known && h ? (
        <div>
          <div>{sentenceOf(h, first)}</div>
          {h.note && <div className="small muted">{h.note}</div>}
          {h.event ? (
            <div className="small section-gap">Event: <Link to={`/events/${h.event.id}`}>{h.event.name}</Link>, {fmtDay(h.event.day)}</div>
          ) : h.on && h.on.length === 10 ? (
            <div className="actions small section-gap">
              <button disabled={act.busy} onClick={makeEvent}>Make it an event</button>
              <span className="muted">“Met {first}” on that day{h.place ? `, at ${h.place}` : ''}, with {first} marked as met there.</span>
            </div>
          ) : (h.place || h.on) ? (
            <div className="small muted section-gap">Add the day you met to make it an event.</div>
          ) : null}
        </div>
      ) : (
        <p className="muted">Where and when did you meet {first}? <button className="link" onClick={() => setEditing(true)}>Add it</button></p>
      )}
      {act.error && <p className="error">{act.error}</p>}
    </section>
  )
}

function HowMetForm({ contactId, first, h, onSaved }: {
  contactId: number; first: string; h: HowMet | null; onSaved: (m: string) => void
}) {
  const [place, setPlace] = useState(h?.place ?? '')
  const [on, setOn] = useState(h?.on ?? '')
  const [through, setThrough] = useState<number | null>(h?.through?.id ?? null)
  const [note, setNote] = useState(h?.note ?? '')
  const [eventId, setEventId] = useState(h?.event ? String(h.event.id) : '')
  const [contacts, setContacts] = useState<Contact[]>([])
  const [evs, setEvs] = useState<EventRow[]>([])
  const act = useAction()
  useEffect(() => {
    get<Contact[]>('/contacts').then(setContacts).catch(() => {})
    get<EventRow[]>('/events').then(setEvs).catch(() => {})
  }, [])

  async function save(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => put(`/contacts/${contactId}/how-met`, {
      place: place || null, on: on || null, through_id: through, note: note || null,
      event_id: eventId ? Number(eventId) : null,
    }))
    if (r !== undefined) onSaved('Saved.')     // null: everything was left blank, so it's cleared
  }

  async function clear() {
    if (!window.confirm(`Forget how you met ${first}? (An event made from it stays.)`)) return
    if (await act.run(() => put(`/contacts/${contactId}/how-met`, {})) !== undefined) onSaved('Cleared.')
  }

  const options = personOptions(contacts, { without: [contactId] })
  return (
    <form className="stack edit-box" onSubmit={save}>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="met-place">Where</label>
          <input id="met-place" value={place} maxLength={120} placeholder="UW, a conference in Austin…"
            onChange={(e) => setPlace(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="met-on">When</label>
          <input id="met-on" value={on} maxLength={10} placeholder="2019, 2019-06 or 2019-06-14"
            onChange={(e) => setOn(e.target.value)} />
        </div>
        <PersonSelect label="Through (optional)" value={through} onChange={setThrough} options={options}
          placeholder="Nobody" />
        {through !== null && <button type="button" className="link small" onClick={() => setThrough(null)}>Nobody</button>}
      </div>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="met-note">Anything else (optional)</label>
          <input id="met-note" value={note} maxLength={200} placeholder="lab partners in Bio 101"
            onChange={(e) => setNote(e.target.value)} />
        </div>
        {evs.length > 0 && (
          <div className="field">
            <label htmlFor="met-event">At an event (optional)</label>
            <select id="met-event" value={eventId} onChange={(e) => setEventId(e.target.value)}>
              <option value="">None</option>
              {evs.filter((e) => !e.upcoming).map((e) => <option key={e.id} value={e.id}>{e.name} ({fmtDay(e.day)})</option>)}
            </select>
          </div>
        )}
      </div>
      <p className="muted small">Just the year is fine. With the whole date you can make it an event; it also goes on {first}’s timeline.</p>
      {act.error && <p className="error">{act.error}</p>}
      <div className="actions">
        <button className="primary" disabled={act.busy}>Save</button>
        {h && <button type="button" disabled={act.busy} onClick={clear}>Forget it</button>}
      </div>
    </form>
  )
}
