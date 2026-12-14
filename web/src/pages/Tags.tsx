import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import { enc } from '../format.ts'
import PeopleChooser from '../components/PeopleChooser.tsx'
import type { Contact, Tag } from '../types.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'

export default function Tags() {
  const [rows, setRows] = useState<Tag[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)

  useEffect(() => {
    get<Tag[]>('/tags').then(setRows)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load tags'))
  }, [])

  const paged = usePaged(rows ?? [], 'tags')

  return (
    <main className="page">
      <div className="page-head">
        <h1>Tags</h1>
        <button className="primary" onClick={() => setAdding((v) => !v)}>{adding ? 'Cancel' : 'New tag'}</button>
      </div>
      <p className="muted small">
        Group people (family, coworkers) to give them holidays and write one message for all of them.
      </p>
      {adding && <NewTag />}
      {error && <p className="error">{error}</p>}
      {rows === null && !error && <p className="muted">Loading…</p>}
      {rows?.length === 0 && <p className="muted empty">No tags yet.</p>}
      <Pager paged={paged} noun="tags" />
      <ul className="contact-list">
        {paged.rows.map((t) => (
          <li key={t.id}>
            <Link to={`/tags/${enc(t.name)}`} className="card contact-row">
              <div><strong>{t.name}</strong> <span className="id-chip" title="Its id, for crm commands">#{t.id}</span></div>
              <div className="row-meta small">
                {t.holidays.map((h) => <span key={h} className="badge">{h}</span>)}
                <span className="muted">{t.members} member(s)</span>
              </div>
            </Link>
          </li>
        ))}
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
