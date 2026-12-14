import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import type { Contact, ContactDetail } from '../types.ts'
import Avatar from '../components/Avatar.tsx'
import ChatPicker from '../components/ChatPicker.tsx'
import { splitTags } from '../format.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import ZoneFill from '../components/ZoneFill.tsx'
import { usePaged } from '../usePaged.ts'
import { fmtUtcDay } from '../prefs.ts'

type Sort = 'name' | 'recent' | 'frequent'

/** Timeframes for "most in touch": the API's days / months parameter, and how to say it. */
const WINDOWS = [
  { key: 'd7', query: 'days=7', label: 'the last 7 days' },
  { key: 'd30', query: 'days=30', label: 'the last 30 days' },
  { key: 'm3', query: 'months=3', label: 'the last 3 months' },
  { key: 'm6', query: 'months=6', label: 'the last 6 months' },
  { key: 'm12', query: 'months=12', label: 'the last 12 months' },
]

function lastContact(c: Contact): string {
  return fmtUtcDay(c.last_contact)
}

export default function Contacts() {
  const [contacts, setContacts] = useState<Contact[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [tag, setTag] = useState('')
  const [show, setShow] = useState<'everyone' | 'person' | 'group' | 'others'>('everyone')
  const [sort, setSort] = useState<Sort>('name')
  const [windowKey, setWindowKey] = useState('m3')
  const [adding, setAdding] = useState(false)
  const span = WINDOWS.find((w) => w.key === windowKey) ?? WINDOWS[2]

  useEffect(() => {
    get<Contact[]>(`/contacts?${span.query}`)
      .then(setContacts)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load contacts'))
  }, [span.query])

  const allTags = useMemo(
    () => [...new Set((contacts ?? []).flatMap((c) => c.tags))].sort((a, b) => a.localeCompare(b)),
    [contacts])

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase()
    const rows = (contacts ?? []).filter((c) =>
      (!tag || c.tags.includes(tag)) &&
      (show === 'everyone' || (show === 'others' ? !c.is_me : c.kind === show)) &&
      (!q || [c.name, c.nickname, c.handle, c.notes, ...c.other_handles].some((v) => v?.toLowerCase().includes(q))))
    if (sort === 'recent') {
      rows.sort((a, b) => (b.last_contact ?? '').localeCompare(a.last_contact ?? ''))
    } else if (sort === 'frequent') {  // stable: ties stay alphabetical
      rows.sort((a, b) => b.recent_messages - a.recent_messages)
    }
    rows.sort((a, b) => Number(b.is_me) - Number(a.is_me))   // you first (stable: the rest keep their order)
    return rows
  }, [contacts, query, tag, show, sort])

  const paged = usePaged(shown, 'contacts', `${query}|${tag}|${show}|${sort}|${windowKey}`)

  return (
    <main className="page">
      <div className="page-head">
        <h1>Contacts</h1>
        <div className="actions">
          <Link className="button-link" to="/suggestions">Suggestions</Link>
          <Link className="button-link" to="/contacts/duplicates">Find duplicates</Link>
          <Link className="button-link" to="/contacts/import">Import from Contacts</Link>
          <button className="primary" onClick={() => setAdding((v) => !v)}>
            {adding ? 'Cancel' : 'Add contact'}
          </button>
        </div>
      </div>

      {adding && <AddContact />}
      <ZoneFill />

      <div className="filters toolbar">
        <div className="field grow">
          <label htmlFor="contact-search">Search</label>
          <input id="contact-search" type="search" value={query} placeholder="Name, nickname, number, notes"
            onChange={(e) => setQuery(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="contact-tag">Tag</label>
          <select id="contact-tag" value={tag} onChange={(e) => setTag(e.target.value)}>
            <option value="">All</option>
            {allTags.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="contact-show">Show</label>
          <select id="contact-show" value={show} onChange={(e) => setShow(e.target.value as typeof show)}>
            <option value="everyone">Everyone</option>
            <option value="person">People</option>
            <option value="group">Group chats</option>
            <option value="others">Everyone but you</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="contact-sort">Sort</label>
          <select id="contact-sort" value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
            <option value="name">Name</option>
            <option value="recent">Last in touch</option>
            <option value="frequent">Most in touch</option>
          </select>
        </div>
        {sort === 'frequent' && (
          <div className="field">
            <label htmlFor="contact-window">Over</label>
            <select id="contact-window" value={windowKey} onChange={(e) => setWindowKey(e.target.value)}>
              {WINDOWS.map((w) => <option key={w.key} value={w.key}>{w.label.replace('the l', 'L')}</option>)}
            </select>
          </div>
        )}
      </div>

      {error && <p className="error">{error}</p>}
      {contacts === null && !error && <p className="muted">Loading…</p>}
      {contacts?.length === 0 && <p className="muted empty">No contacts yet. Add one above.</p>}
      {contacts && contacts.length > 0 && shown.length === 0 && (
        <p className="muted empty">Nobody matches.</p>
      )}

      <Pager paged={paged} noun="contacts" />
      <ul className="contact-list">
        {paged.rows.map((c) => (
          <li key={c.id}>
            <Link to={`/contacts/${c.id}`} className="card contact-row">
              <div className="contact-main">
                <Avatar id={c.id} name={c.name} photoId={c.photo_id} kind={c.kind} />
                <div>
                <strong>{c.name}</strong> <span className="id-chip" title="Its id, for crm commands">#{c.id}</span>
                {c.nickname && <span className="muted"> ({c.nickname})</span>}
                {c.is_me && <span className="badge you">you</span>}
                {c.kind === 'group' && <span className="badge">group</span>}
                <div className="muted small">{c.kind === 'group' ? 'Group chat' : c.handle}</div>
                {c.notes && <div className="muted small about-line">{c.notes}</div>}
                </div>
              </div>
              <div className="row-meta small">
                {c.tags.map((t) => <span key={t} className="badge">{t}</span>)}
                <span className="muted">{c.occasions} occasion(s)</span>
                {sort === 'frequent'
                  ? <span className="muted">{c.recent_messages} message(s) in {span.label}</span>
                  : <span className="muted">last in touch {lastContact(c)}</span>}
              </div>
            </Link>
          </li>
        ))}
      </ul>
      <Pager paged={paged} noun="contacts" />
    </main>
  )
}

function AddContact() {
  const navigate = useNavigate()
  const { run, busy, error } = useAction()
  const [name, setName] = useState('')
  const [handle, setHandle] = useState('')
  const [nickname, setNickname] = useState('')
  const [kind, setKind] = useState<'person' | 'group'>('person')
  const [tags, setTags] = useState('')

  async function submit(e: FormEvent) {
    e.preventDefault()
    const made = await run(() => post<ContactDetail>('/contacts', {
      name, handle, kind, nickname: nickname || null, tags: splitTags(tags),
    }))
    if (made) navigate(`/contacts/${made.id}`)
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <h2>New contact</h2>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="new-name">Name</label>
          <input id="new-name" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="new-kind">Kind</label>
          <select id="new-kind" value={kind} onChange={(e) => setKind(e.target.value as 'person' | 'group')}>
            <option value="person">Person</option>
            <option value="group">Group chat</option>
          </select>
        </div>
      </div>
      {kind === 'group' && (
        <ChatPicker selected={handle} onPick={(c) => {
          setHandle(c.id)
          if (c.named && !name.trim()) setName(c.name)
        }} />
      )}
      <div className="filters">
        <div className="field grow">
          <label htmlFor="new-handle">{kind === 'group' ? 'Chat id (filled in when you pick a chat)' : 'Phone or email'}</label>
          <input id="new-handle" required value={handle} onChange={(e) => setHandle(e.target.value)}
            placeholder={kind === 'group' ? 'iMessage;+;chat…' : '+12065550100'} />
        </div>
        <div className="field">
          <label htmlFor="new-nickname">Nickname (optional)</label>
          <input id="new-nickname" value={nickname} onChange={(e) => setNickname(e.target.value)} />
        </div>
      </div>
      <div className="field">
        <label htmlFor="new-tags">Tags (comma-separated, optional)</label>
        <input id="new-tags" value={tags} onChange={(e) => setTags(e.target.value)} placeholder="family, college" />
      </div>
      {error && <p className="error">{error}</p>}
      <div className="actions">
        <button className="primary" disabled={busy}>Add</button>
      </div>
    </form>
  )
}
