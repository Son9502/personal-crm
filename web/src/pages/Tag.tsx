import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError, del, get, patch, post } from '../api.ts'
import PeopleChooser from '../components/PeopleChooser.tsx'
import MessagesSection from '../components/MessagesSection.tsx'
import { describeChanges, enc, INTERVALS } from '../format.ts'
import type { Contact, Holiday, Tag as TagRow } from '../types.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'

export default function Tag() {
  const name = useParams().name ?? ''
  const navigate = useNavigate()
  const [tag, setTag] = useState<TagRow | null>(null)
  const [members, setMembers] = useState<{ id: number; name: string }[]>([])
  const [contacts, setContacts] = useState<Contact[]>([])
  const [holidays, setHolidays] = useState<Holiday[]>([])
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [picked, setPicked] = useState<number[]>([])
  const [dropping, setDropping] = useState<number[]>([])   // members ticked to remove
  const [renaming, setRenaming] = useState(false)
  const [newName, setNewName] = useState(name)
  const act = useAction()

  const load = useCallback(async () => {
    try {
      const [all, m, cs, hs] = await Promise.all([
        get<TagRow[]>('/tags'), get<{ id: number; name: string }[]>(`/tags/${enc(name)}/contacts`),
        get<Contact[]>('/contacts'), get<Holiday[]>('/holidays')])
      const row = all.find((t) => t.name.toLowerCase() === name.toLowerCase())
      if (!row) throw new ApiError(404, `No tag '${name}'`)
      setTag(row); setMembers(m); setContacts(cs); setHolidays(hs); setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load this tag')
    }
  }, [name])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const changed = (m: string) => { setFlash(m); void load() }

  async function addMembers(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => post<{ tagged: number; added: number; removed: number; retired: number }>(
      `/tags/${enc(name)}/contacts`, { contact_ids: picked }))
    if (r) { setPicked([]); setAdding(false); changed(`Added ${r.tagged}. ${describeChanges(r)}`) }
  }

  async function removeMember(c: { id: number; name: string }) {
    const r = await act.run(() => del<{ added: number; removed: number; retired: number }>(
      `/tags/${enc(name)}/contacts/${c.id}`))
    if (r) changed(`Removed ${c.name}. ${describeChanges(r)}`)
  }

  async function removeTicked() {
    const n = dropping.length
    if (!window.confirm(`Take ${name} off ${n} ${n === 1 ? 'person' : 'people'}?`)) return
    const r = await act.run(() => post<{ untagged: number; added: number; removed: number; retired: number }>(
      `/tags/${enc(name)}/contacts/remove`, { contact_ids: dropping }))
    if (r) { setDropping([]); changed(`Removed ${r.untagged}. ${describeChanges(r)}`) }
  }

  async function rename(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => patch(`/tags/${enc(name)}`, { name: newName.trim() }))
    if (r) { setRenaming(false); navigate(`/tags/${enc(newName.trim())}`, { replace: true }) }
  }

  async function remove() {
    if (!window.confirm(`Delete the tag ${name}?\n\nIt comes off ${members.length} contact(s), holidays it gave them are taken back (unless they have them another way), and its messages are deleted.`)) return
    const r = await act.run(() => del(`/tags/${enc(name)}`))
    if (r) navigate('/tags')
  }

  const pagedMembers = usePaged(members, 'tag-members')

  if (error && !tag) return <main className="page"><p className="error">{error}</p><Link to="/tags">All tags</Link></main>
  if (!tag) return <main className="page"><p className="muted">Loading…</p></main>

  const memberIds = new Set(members.map((m) => m.id))
  const given = holidays.filter((h) => h.tags.some((t) => t.toLowerCase() === tag.name.toLowerCase()))

  return (
    <main className="page">
      <p className="small"><Link to="/tags">← All tags</Link></p>
      <div className="page-head">
        {renaming ? (
          <form className="filters" onSubmit={rename}>
            <div className="field">
              <label htmlFor="rename">New name</label>
              <input id="rename" required value={newName} onChange={(e) => setNewName(e.target.value)} autoFocus />
            </div>
            <button className="primary" disabled={act.busy}>Rename</button>
            <button type="button" onClick={() => setRenaming(false)}>Cancel</button>
          </form>
        ) : <h1>{tag.name} <span className="id-chip" title="Its id, for crm commands">#{tag.id}</span></h1>}
        {!renaming && (
          <div className="actions">
            <button onClick={() => { setNewName(tag.name); setRenaming(true) }}>Rename</button>
            <button className="danger-quiet" disabled={act.busy} onClick={remove}>Delete</button>
          </div>
        )}
      </div>
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      <div className="stack">
        <TagInterval tag={tag} onSaved={changed} />

        <section className="card stack">
          <div className="section-head">
            <h2>Members ({members.length})</h2>
            <button onClick={() => setAdding((v) => !v)}>{adding ? 'Cancel' : 'Add people'}</button>
          </div>
          {adding && (
            <form className="stack edit-box" onSubmit={addMembers}>
              <PeopleChooser contacts={contacts.filter((c) => !memberIds.has(c.id) && !c.is_me)} picked={picked}
                onChange={setPicked} listKey="tag-add" caption={`Everyone not in ${tag.name} yet`} />
              <div className="actions"><button className="primary" disabled={act.busy || picked.length === 0}>
                {picked.length ? `Add ${picked.length} to ${tag.name}` : 'Tick the people to add'}</button></div>
            </form>
          )}
          {members.length === 0 && <p className="muted">Nobody.</p>}
          {members.length > 0 && (
            <div className="actions small">
              <button className="link" disabled={dropping.length === members.length}
                onClick={() => setDropping(members.map((m) => m.id))}>Tick everyone</button>
              <button className="link" disabled={dropping.length === 0} onClick={() => setDropping([])}>Tick no one</button>
              {dropping.length > 0 && (
                <button className="danger-quiet" disabled={act.busy} onClick={removeTicked}>
                  Remove {dropping.length} from {tag.name}</button>
              )}
            </div>
          )}
          <ul className="plain chips">
            {pagedMembers.rows.map((c) => (
              <li key={c.id} className="chip">
                <input type="checkbox" aria-label={`Tick ${c.name} to remove`} checked={dropping.includes(c.id)}
                  onChange={(e) => setDropping(e.target.checked ? [...dropping, c.id] : dropping.filter((i) => i !== c.id))} />
                <Link to={`/contacts/${c.id}`}>{c.name}</Link>
                <button className="link" disabled={act.busy} aria-label={`Remove ${c.name}`}
                  onClick={() => removeMember(c)}>×</button>
              </li>
            ))}
          </ul>
          <Pager paged={pagedMembers} noun="members" />
        </section>

        <section className="card stack">
          <h2>Holidays it gives</h2>
          {given.length === 0 ? <p className="muted">None. Give one from a holiday's page.</p> : (
            <ul className="plain chips">
              {given.map((h) => <li key={h.id} className="chip"><Link to={`/holidays/${h.id}`}>{h.name}</Link></li>)}
            </ul>
          )}
        </section>

        <MessagesSection tag={tag.name} />
      </div>
    </main>
  )
}

/** Reach out to everyone with this tag at least this often. */
function TagInterval({ tag, onSaved }: { tag: TagRow; onSaved: (m: string) => void }) {
  const preset = tag.every_days === null ? '' : INTERVALS.some(([d]) => d === tag.every_days)
    ? String(tag.every_days) : 'custom'
  const [choice, setChoice] = useState(preset)
  const [custom, setCustom] = useState(tag.every_days && preset === 'custom' ? String(tag.every_days) : '')
  const act = useAction()

  async function save(e: FormEvent) {
    e.preventDefault()
    const every = choice === '' ? null : choice === 'custom' ? Number(custom) : Number(choice)
    const r = await act.run(() => patch(`/tags/${enc(tag.name)}`, { every_days: every }))
    if (r) onSaved(every ? 'Saved: members show up in Reach out once it\u2019s been longer than that.' : 'Interval off.')
  }

  return (
    <section className="card stack">
      <h2>Keep in touch</h2>
      <form className="filters" onSubmit={save}>
        <div className="field">
          <label htmlFor="tag-every">Reach out to everyone here</label>
          <select id="tag-every" value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value="">No interval</option>
            {INTERVALS.map(([d, label]) => <option key={d} value={String(d)}>{label}</option>)}
            <option value="custom">Every … days</option>
          </select>
        </div>
        {choice === 'custom' && (
          <div className="field">
            <label htmlFor="tag-days">Days</label>
            <input id="tag-days" type="number" min={1} max={3650} required value={custom}
              onChange={(e) => setCustom(e.target.value)} />
          </div>
        )}
        <button className="primary" disabled={act.busy}>Save</button>
      </form>
      <p className="muted small">With several tags the most frequent wins; a person’s own setting beats both.</p>
      <label className="check">
        <input type="checkbox" disabled={act.busy} checked={Boolean(tag.protected)} onChange={async (e) => {
          const on = e.target.checked
          if (await act.run(() => patch(`/tags/${enc(tag.name)}`, { protected: on }))) {
            onSaved(on ? 'Protected: the tidy-up waits longer before suggesting to archive them.' : 'Not protected.')
          }
        }} />
        Protected: the monthly tidy-up waits longer before suggesting to archive anyone here
      </label>
      <label className="check">
        <input type="checkbox" disabled={act.busy} checked={Boolean(tag.reach_out)} onChange={async (e) => {
          const on = e.target.checked
          if (await act.run(() => patch(`/tags/${enc(tag.name)}`, { reach_out: on }))) {
            onSaved(on ? 'Reach-out reminders on for this tag.'
              : 'Reach-out reminders off for this tag (people with their own interval still get theirs).')
          }
        }} />
        Reach-out reminders (“it’s been a while”) for people here
      </label>
      {act.error && <p className="error">{act.error}</p>}
    </section>
  )
}
