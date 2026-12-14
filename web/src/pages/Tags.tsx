import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import Avatar from '../components/Avatar.tsx'
import { enc, gapText } from '../format.ts'
import PeopleChooser from '../components/PeopleChooser.tsx'
import type { Contact, DueRow, Tag } from '../types.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'

const FACES = 5

/** Tags as cards: who's in each, how often to reach out, who's slipping and how much you've talked. */
export default function Tags() {
  const [rows, setRows] = useState<Tag[] | null>(null)
  const [contacts, setContacts] = useState<Contact[]>([])
  const [due, setDue] = useState<DueRow[]>([])
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)

  useEffect(() => {
    get<Tag[]>('/tags').then(setRows)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load tags'))
    get<Contact[]>('/contacts?days=30').then(setContacts).catch(() => {})
    get<DueRow[]>('/due').then(setDue).catch(() => {})
  }, [])

  const byTag = useMemo(() => {
    const m = new Map<string, { people: Contact[]; messages: number; slipping: number }>()
    const at = (t: string) => m.get(t) ?? (m.set(t, { people: [], messages: 0, slipping: 0 }), m.get(t)!)
    for (const c of contacts) {
      for (const t of c.tags) { const x = at(t); x.people.push(c); x.messages += c.recent_messages }
    }
    for (const d of due) for (const t of d.tags) at(t).slipping += 1
    return m
  }, [contacts, due])

  const paged = usePaged(rows ?? [], 'tags')

  return (
    <main className="page page-wide">
      <div className="page-head">
        <div>
          <h1>Tags</h1>
          <p className="muted">Groups of people: give them holidays, a reach-out rhythm, and one message for all of them.</p>
        </div>
        <button className="primary" onClick={() => setAdding((v) => !v)}>{adding ? 'Cancel' : 'New tag'}</button>
      </div>
      {adding && <NewTag />}
      {error && <p className="error">{error}</p>}
      {rows === null && !error && <p className="muted">Loading…</p>}
      {rows?.length === 0 && <p className="muted empty">No tags yet.</p>}
      <Pager paged={paged} noun="tags" />
      <ul className="plain tag-grid">
        {paged.rows.map((t) => {
          const info = byTag.get(t.name)
          const faces = [...(info?.people ?? [])].sort((a, b) => (b.photo_id ? 1 : 0) - (a.photo_id ? 1 : 0)
            || b.recent_messages - a.recent_messages).slice(0, FACES)
          return (
            <li key={t.id}>
              <Link to={`/tags/${enc(t.name)}`} className="card tag-card">
                <span className="tag-card-head">
                  <strong>{t.name}</strong>
                  <span className="small muted">{t.members} {t.members === 1 ? 'person' : 'people'}</span>
                </span>
                {faces.length > 0 && (
                  <span className="face-stack" aria-hidden="true">
                    {faces.map((c) => <Avatar key={c.id} id={c.id} name={c.name} photoId={c.photo_id} kind={c.kind} size={30} />)}
                    {t.members > faces.length && <span className="face-more">+{t.members - faces.length}</span>}
                  </span>
                )}
                <span className="tag-facts small">
                  <span className="muted">Reach out</span>
                  <span>{t.reach_out === 0 ? 'Off' : t.every_days ? `every ${gapText(t.every_days)}` : 'Not set'}</span>
                  <span className="muted">Slipping</span>
                  <span className={info?.slipping ? 'warn-text' : 'muted'}>{info?.slipping
                    ? `${info.slipping} ${info.slipping === 1 ? 'person' : 'people'}` : 'Nobody'}</span>
                  <span className="muted">Messages, 30 days</span>
                  <span>{info?.messages ?? 0}</span>
                  {t.holidays.length > 0 && <>
                    <span className="muted">Holidays</span>
                    <span>{t.holidays.join(', ')}</span>
                  </>}
                </span>
                {t.protected ? <span className="small muted">Protected from the tidy-up</span> : null}
              </Link>
            </li>
          )
        })}
      </ul>
    </main>
  )
}

function NewTag() {
  const navigate = useNavigate()
  const { run, busy, error } = useAction()
  const [name, setName] = useState('')
  const [contacts, setContacts] = useState<Contact[]>([])
  const [picked, setPicked] = useState<number[]>([])
  useEffect(() => { get<Contact[]>('/contacts').then(setContacts).catch(() => {}) }, [])

  async function submit(e: FormEvent) {
    e.preventDefault()
    const r = await run(() => post(`/tags/${enc(name.trim())}/contacts`, { contact_ids: picked }))
    if (r) navigate(`/tags/${enc(name.trim())}`)
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <div className="field">
        <label htmlFor="nt-name">Name</label>
        <input id="nt-name" required value={name} onChange={(e) => setName(e.target.value)} placeholder="family" />
      </div>
      <PeopleChooser contacts={contacts.filter((c) => !c.is_me)} picked={picked} onChange={setPicked} listKey="tag-new"
        caption="Members (a tag needs at least one)" />
      {error && <p className="error">{error}</p>}
      <div className="actions">
        <button className="primary" disabled={busy || !name.trim() || picked.length === 0}>
          {picked.length ? `Create with ${picked.length} ${picked.length === 1 ? 'person' : 'people'}` : 'Create'}</button>
      </div>
    </form>
  )
}
