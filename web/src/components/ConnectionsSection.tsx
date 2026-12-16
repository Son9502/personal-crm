import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { ApiError, del, get, patch, post, put } from '../api.ts'
import { fmtDay } from '../prefs.ts'
import type { Contact, ContactConnections, EventRow, LinkKind, NamedCircle, Suggestion } from '../types.ts'
import { useAction } from '../useAction.ts'
import PersonSelect from './PersonSelect.tsx'
import { LINK_KINDS, kindLabel, personOptions } from '../connectionsShared.ts'

/** A contact's connections: who you met them through, who you met through them, who they
 *  know, and suggestions from group chats and events. */
export default function ConnectionsSection({ contactId, name, isMe }: { contactId: number; name: string; isMe: boolean }) {
  const [data, setData] = useState<ContactConnections | null>(null)
  const [contacts, setContacts] = useState<Contact[]>([])
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [editingLink, setEditingLink] = useState<number | null>(null)
  const act = useAction()
  const first = name.split(' ')[0]

  const load = useCallback(async () => {
    try {
      const [d, cs] = await Promise.all([get<ContactConnections>(`/contacts/${contactId}/connections`),
        get<Contact[]>('/contacts')])
      setData(d); setContacts(cs); setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load connections')
    }
  }, [contactId])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const done = (m: string | null) => { setFlash(m); void load() }

  async function clearMet() {
    if (await act.run(() => put(`/contacts/${contactId}/met-through`, { through_id: null }))) done('Cleared.')
  }

  async function unlink(id: number, other: string) {
    if (!window.confirm(`Remove the link between ${name} and ${other}?`)) return
    if (await act.run(() => del(`/connections/${id}`))) done('Removed.')
  }

  if (error) return <section className="card"><p className="error">{error}</p></section>
  if (!data) return <section className="card"><p className="muted">Loading…</p></section>

  const count = data.links.length + (data.met_through ? 1 : 0) + data.introduced.length
  const met = data.met_through

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>Connections ({count})</h2>
        <button onClick={() => setAdding((v) => !v)}>{adding ? 'Cancel' : 'Add a connection'}</button>
      </div>
      {flash && <p className="ok" role="status">{flash}</p>}
      {act.error && <p className="error">{act.error}</p>}
      {isMe && <p className="muted small">You’re the middle of the <Link to="/connections">connections graph</Link>.
        Link yourself to people here (friends, work, family or other, with a note like “best friends”); people you
        don’t link hang off you with a faint line.</p>}
      {adding && <AddConnection contactId={contactId} first={first} isMe={isMe} contacts={contacts}
        onDone={(m) => { setAdding(false); done(m) }} />}

      {met && (
        <div className="conn-met">
          <div>
            You met {first} through <Link to={`/contacts/${met.id}?tab=people`}><strong>{met.name}</strong></Link>
            <div className="muted small">
              {met.note}
              {met.event && <>{met.note ? ' · ' : ''}<Link to={`/events/${met.event.id}`}>{met.event.name}</Link>, {fmtDay(met.event.day)}</>}
            </div>
          </div>
          <button className="link small" disabled={act.busy} onClick={clearMet}>Clear</button>
        </div>
      )}
      {data.introduced.length > 0 && (
        <div>
          <span className="muted small">You met through {first}:</span>{' '}
          {data.introduced.map((p, i) => (
            <span key={p.id}>{i ? ', ' : ''}<Link to={`/contacts/${p.id}?tab=people`}>{p.name}</Link></span>
          ))}
        </div>
      )}
      {data.links.length > 0 && (
        <ul className="plain event-people">
          {data.links.map((x) => (
            <li key={`${x.id ?? 'f'}-${x.other.id}`} className="event-person">
              <div className="meta">
                {x.other.me ? <strong>You</strong> : <Link to={`/contacts/${x.other.id}?tab=people`}>{x.other.name}</Link>}
                <span className={`badge conn-k-${x.kind}`}>{x.word}</span>
                {x.note && <span className="muted small">{x.note}</span>}
                {x.id !== null ? (
                  <>
                    <button className="link small" disabled={act.busy}
                      onClick={() => setEditingLink(editingLink === x.id ? null : x.id)}>{editingLink === x.id ? 'Cancel' : 'Edit'}</button>
                    <button className="link small" disabled={act.busy} onClick={() => unlink(x.id as number, x.other.name)}>Remove</button>
                  </>
                ) : <Link to={`/contacts/${contactId}?tab=people`} className="small muted">from Family</Link>}
              </div>
              {x.id !== null && editingLink === x.id && (
                <EditLink id={x.id} kind={x.kind} note={x.note} other={x.other.me ? 'you' : x.other.name}
                  onDone={(m) => { setEditingLink(null); done(m) }} />
              )}
            </li>
          ))}
        </ul>
      )}
      {!isMe && <CirclesRow contactId={contactId} first={first} inCircles={data.circles} onDone={done} />}
      {count === 0 && !adding && <p className="muted">{isMe ? 'Nobody linked to you yet.'
        : `None yet. Say who you met ${first} through, how you know ${first}, or who ${first} knows.`}</p>}
      {!isMe && <p className="small"><Link to={`/connections?focus=${contactId}`}>See {first} on the connections graph</Link></p>}
      <Suggestions items={data.suggestions} focus={contactId} onDone={done} />
    </section>
  )
}

/** "In circles: Uni friends ×, Book club ×  [Add to a circle ▾]": the named circles
 *  they're in, with a way to put them in another (or a new one). */
function CirclesRow({ contactId, first, inCircles, onDone }: {
  contactId: number; first: string; inCircles: { id: number; name: string }[]; onDone: (m: string) => void
}) {
  const [all, setAll] = useState<NamedCircle[]>([])
  const [pick, setPick] = useState('')
  const [newName, setNewName] = useState('')
  const act = useAction()
  useEffect(() => { get<NamedCircle[]>('/circles').then(setAll).catch(() => {}) }, [inCircles])
  const mine = new Set(inCircles.map((c) => c.id))
  const others = all.filter((c) => !mine.has(c.id))

  async function add(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => pick === 'new'
      ? post('/circles', { name: newName, contact_ids: [contactId] })
      : post(`/circles/${pick}/people`, { contact_ids: [contactId] }))
    if (r) {
      const name = pick === 'new' ? newName.trim() : all.find((c) => String(c.id) === pick)?.name
      setPick(''); setNewName(''); onDone(`Added ${first} to ${name}.`)
    }
  }
  async function takeOut(c: { id: number; name: string }) {
    if (await act.run(() => post(`/circles/${c.id}/people/remove`, { contact_ids: [contactId] }))) {
      onDone(`Took ${first} out of ${c.name}.`)
    }
  }

  return (
    <form className="stack conn-circles" onSubmit={add}>
      <div className="filters">
        <div className="field grow">
          <span className="muted small">In circles</span>
          {inCircles.length > 0 ? (
            <ul className="plain chips">
              {inCircles.map((c) => (
                <li key={c.id} className="chip">
                  <Link to={`/connections?circle=${c.id}`}>{c.name}</Link>
                  <button type="button" className="link" disabled={act.busy} aria-label={`Take ${first} out of ${c.name}`}
                    onClick={() => takeOut(c)}>×</button>
                </li>
              ))}
            </ul>
          ) : <span className="muted small">None yet: circles are groups you name, like “Uni friends”.</span>}
        </div>
        <div className="field">
          <label htmlFor={`circle-pick-${contactId}`}>Add to a circle</label>
          <select id={`circle-pick-${contactId}`} value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">Choose…</option>
            {others.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            <option value="new">New circle…</option>
          </select>
        </div>
        {pick === 'new' && (
          <div className="field">
            <label htmlFor={`circle-new-${contactId}`}>Its name</label>
            <input id={`circle-new-${contactId}`} value={newName} maxLength={60} placeholder="Uni friends" autoFocus
              onChange={(e) => setNewName(e.target.value)} />
          </div>
        )}
        {pick && <div className="field"><span aria-hidden="true">&nbsp;</span>
          <button className="primary" disabled={act.busy || (pick === 'new' && !newName.trim())}>Add</button></div>}
      </div>
      {act.error && <p className="error">{act.error}</p>}
    </form>
  )
}

/** Change how two people know each other, and the note, in place (no remove and re-add). */
function EditLink({ id, kind, note, other, onDone }: {
  id: number; kind: LinkKind; note: string | null; other: string; onDone: (m: string) => void
}) {
  const [k, setK] = useState<LinkKind>(kind)
  const [n, setN] = useState(note ?? '')
  const act = useAction()

  async function save(e: FormEvent) {
    e.preventDefault()
    if (await act.run(() => patch(`/connections/${id}`, { kind: k, note: n.trim() }))) onDone(`Saved: ${kindLabel(k).toLowerCase()} with ${other}.`)
  }

  return (
    <form className="filters edit-box" onSubmit={save} aria-label={`Edit the link with ${other}`}>
      <div className="field">
        <label htmlFor={`link-kind-${id}`}>How they know each other</label>
        <select id={`link-kind-${id}`} value={k} onChange={(e) => setK(e.target.value as LinkKind)}>
          {LINK_KINDS.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}
        </select>
      </div>
      <div className="field grow">
        <label htmlFor={`link-note-${id}`}>Note (empty: none)</label>
        <input id={`link-note-${id}`} value={n} maxLength={200} onChange={(e) => setN(e.target.value)} />
      </div>
      <button className="primary" disabled={act.busy || (k === kind && n.trim() === (note ?? ''))}>Save</button>
      {act.error && <p className="error">{act.error}</p>}
    </form>
  )
}

function AddConnection({ contactId, first, isMe, contacts, onDone }: {
  contactId: number; first: string; isMe: boolean; contacts: Contact[]; onDone: (m: string) => void
}) {
  const [other, setOther] = useState<number | null>(null)
  const [how, setHow] = useState<'met' | 'introduced' | LinkKind>(isMe ? 'friends' : 'met')
  const [note, setNote] = useState('')
  const [eventId, setEventId] = useState('')
  const [evs, setEvs] = useState<EventRow[]>([])
  const act = useAction()
  useEffect(() => { get<EventRow[]>('/events').then(setEvs).catch(() => {}) }, [])
  const me = contacts.find((c) => c.is_me)
  const withYou = !isMe && other !== null && other === me?.id    // you and this person
  const linkOnly = isMe || withYou
  const kind = linkOnly && (how === 'met' || how === 'introduced') ? 'friends' : how

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (other === null) return
    const ev = eventId ? Number(eventId) : null
    const r = await act.run(() => kind === 'met'
      ? put(`/contacts/${contactId}/met-through`, { through_id: other, note: note || null, event_id: ev })
      : kind === 'introduced'
        ? put(`/contacts/${other}/met-through`, { through_id: contactId, note: note || null, event_id: ev })
        : post('/connections', { a: contactId, b: other, kind, note: note || null }))
    if (r) onDone('Saved.')
  }

  const introducing = kind === 'met' || kind === 'introduced'
  return (
    <form className="stack edit-box" onSubmit={submit}>
      <div className="filters">
        <PersonSelect label="Who" value={other} onChange={setOther}
          options={personOptions(contacts, { withMe: !isMe, without: [contactId] })} />
        <div className="field">
          <label htmlFor="conn-how">How</label>
          <select id="conn-how" value={kind} onChange={(e) => setHow(e.target.value as typeof how)}>
            {LINK_KINDS.filter((k) => k.key !== 'other').map((k) => <option key={k.key} value={k.key}>
              {linkOnly ? `You and ${isMe ? 'them' : first}: ${k.label.toLowerCase()}` : k.label}</option>)}
            {!linkOnly && <option value="met">Met through: you met {first} through them</option>}
            {!linkOnly && <option value="introduced">Met through: you met them through {first}</option>}
            <option value="other">{linkOnly ? `You and ${isMe ? 'them' : first}: other` : 'Other'}</option>
          </select>
        </div>
        <div className="field grow">
          <label htmlFor="conn-note">{introducing ? 'Where or when (optional)' : 'Note (optional)'}</label>
          <input id="conn-note" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)}
            placeholder={introducing ? '2021, Jo’s birthday' : linkOnly ? 'best friends' : 'same team at work'} />
        </div>
        {introducing && evs.length > 0 && (
          <div className="field">
            <label htmlFor="conn-event">At an event (optional)</label>
            <select id="conn-event" value={eventId} onChange={(e) => setEventId(e.target.value)}>
              <option value="">None</option>
              {evs.filter((e) => !e.upcoming).map((e) => <option key={e.id} value={e.id}>{e.name} ({fmtDay(e.day)})</option>)}
            </select>
          </div>
        )}
      </div>
      {!isMe && <p className="muted small">Pick <strong>You</strong> under Who for how you and {first} know each other.
        You can have both: met through someone, and friends.</p>}
      {act.error && <p className="error">{act.error}</p>}
      <div className="actions"><button className="primary" disabled={act.busy || other === null}>Add</button></div>
    </form>
  )
}

const BATCH = 5

/** "Sam and Tom are both in Climbing crew. Do they know each other?" Link them / Not related.
 *  A few at a time (Show more), in a list that scrolls once it's long; or, with oneAtATime,
 *  a single card with Next (the Connections page's side panel). */
export function Suggestions({ items, focus, onDone, oneAtATime = false }: {
  items: Suggestion[]; focus?: number; onDone: (m: string) => void; oneAtATime?: boolean
}) {
  const act = useAction()
  const [shown, setShown] = useState(BATCH)
  const [at, setAt] = useState(0)
  if (items.length === 0) return null
  const left = items.length - shown
  const i = at % items.length   // the list shrinks as you answer; wrap round rather than run off the end

  async function linkThem(s: Suggestion) {
    if (await act.run(() => post('/connections', { a: s.a.id, b: s.b.id, kind: s.kind }))) {
      onDone(`Linked ${s.a.name} and ${s.b.name}: ${kindLabel(s.kind).toLowerCase()} (change it on either page).`)
    }
  }
  async function notRelated(s: Suggestion) {
    if (await act.run(() => post('/connections/dismiss', { a: s.a.id, b: s.b.id }))) onDone('Won’t suggest them again.')
  }

  if (oneAtATime) {
    const s = items[i]
    return (
      <div className="stack conn-suggest">
        <div className="section-head">
          <h2>Suggestions</h2>
          <span className="muted small">{i + 1} of {items.length}</span>
        </div>
        {act.error && <p className="error">{act.error}</p>}
        <p className="conn-suggestion-one">
          <Link to={`/contacts/${s.a.id}?tab=people`}>{s.a.name}</Link> and{' '}
          <Link to={`/contacts/${s.b.id}?tab=people`}>{s.b.name}</Link> are {s.reasons.join(', and ')}.
          Do they know each other?
        </p>
        <div className="actions small">
          <button className="primary" disabled={act.busy} onClick={() => linkThem(s)}
            title={`Link them as ${kindLabel(s.kind).toLowerCase()}`}>Link as {kindLabel(s.kind).toLowerCase()}</button>
          <button disabled={act.busy} onClick={() => notRelated(s)}>Not related</button>
          {items.length > 1 && <button className="link" onClick={() => setAt(i + 1)}>Next</button>}
        </div>
        <p className="muted small">From group chat members, who was at an event and shared tags, never message text.</p>
      </div>
    )
  }

  return (
    <div className="stack conn-suggest">
      <h3>Suggested ({items.length})</h3>
      {act.error && <p className="error">{act.error}</p>}
      <ul className="plain stack conn-suggest-list">
        {items.slice(0, shown).map((s) => {
          const [x, y] = focus === s.b.id ? [s.b, s.a] : [s.a, s.b]
          return (
            <li key={`${s.a.id}-${s.b.id}`} className="conn-suggestion">
              <span>
                <Link to={`/contacts/${x.id}?tab=people`}>{x.name}</Link> and{' '}
                <Link to={`/contacts/${y.id}?tab=people`}>{y.name}</Link> are {s.reasons.join(', and ')}.
                Do they know each other?
              </span>
              <span className="actions small">
                <button disabled={act.busy} onClick={() => linkThem(s)}
                  title={`Link them as ${kindLabel(s.kind).toLowerCase()}`}>
                  Link them{s.kind !== 'friends' ? ` (${kindLabel(s.kind).toLowerCase()})` : ''}</button>
                <button className="link" disabled={act.busy} onClick={() => notRelated(s)}>Not related</button>
              </span>
            </li>
          )
        })}
      </ul>
      {(left > 0 || shown > BATCH) && (
        <div className="actions small">
          {left > 0 && <button className="link" onClick={() => setShown(shown + BATCH)}>
            Show {Math.min(BATCH, left)} more ({left} left)</button>}
          {left > BATCH && <button className="link" onClick={() => setShown(items.length)}>Show all</button>}
          {shown > BATCH && <button className="link" onClick={() => setShown(BATCH)}>Show fewer</button>}
        </div>
      )}
      <p className="muted small">From group chat members, who was at an event and shared tags, never message text.</p>
    </div>
  )
}
