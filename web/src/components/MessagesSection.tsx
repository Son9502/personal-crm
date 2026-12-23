import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { del, get, patch, post } from '../api.ts'
import { enc, PLACEHOLDERS } from '../format.ts'
import type { Contact, Holiday, Scope, Tag, WrittenMessage } from '../types.ts'
import { useAction } from '../useAction.ts'

/** Written holiday messages, narrowed to one holiday, one contact or one tag. */
interface Props {
  holiday?: { id: number; name: string }
  contactId?: number
  tag?: string
  /** Import box: several at once, one per line (a holiday's page: its pool or a tag's;
   *  a tag's page: its messages for one of the holidays it gives). */
  allowImport?: boolean
  /** Only these holidays to write for (a tag's page: the ones it gives). Empty: none to
   *  write for yet, and `noHolidays` says why. */
  holidayChoices?: { id: number; name: string }[]
  noHolidays?: string
}

const SCOPE_TEXT: Record<Scope, string> = {
  personal: 'for one person', tag: 'for everyone with a tag (several: one picked per person)', pool: 'pool: one picked per person',
}

export default function MessagesSection({ holiday, contactId, tag, allowImport, holidayChoices, noHolidays }: Props) {
  const [rows, setRows] = useState<WrittenMessage[] | null>(null)
  const [stale, setStale] = useState<number[]>([])
  const [flash, setFlash] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [importing, setImporting] = useState(false)
  const redraft = useAction()

  const query = new URLSearchParams()
  if (holiday) query.set('holiday', String(holiday.id))
  if (contactId !== undefined) query.set('contact_id', String(contactId))
  if (tag) query.set('tag', tag)
  const qs = query.toString()

  const load = useCallback(async () => {
    try { setRows(await get<WrittenMessage[]>(`/messages?${qs}`)) } catch { setRows([]) }
  }, [qs])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  /** After a change: show what happened, and offer to redraft drafts using old text. */
  function changed(message: string, staleIds: number[] = []) {
    setFlash(message)
    setStale(staleIds)
    setAdding(false)
    setImporting(false)
    void load()
  }

  async function redraftAll() {
    const done = await redraft.run(async () => {
      for (const id of stale) await post(`/outbox/${id}/redraft`)
      return stale.length
    })
    if (done !== undefined) changed(`Redrafted ${done} draft(s) with the new text.`)
  }

  const title = contactId !== undefined ? 'Personal holiday messages'
    : tag ? `Holiday messages for ${tag}` : 'Written messages'

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>{title}</h2>
        <div className="actions">
          {allowImport && (
            <button disabled={!holiday && holidayChoices?.length === 0}
              onClick={() => { setImporting((v) => !v); setAdding(false) }}>
              {importing ? 'Cancel' : 'Import several'}
            </button>
          )}
          <button disabled={holidayChoices?.length === 0} onClick={() => { setAdding((v) => !v); setImporting(false) }}>
            {adding ? 'Cancel' : 'Write one'}
          </button>
        </div>
      </div>
      <p className="muted small">
        Written ahead of time and used when the holiday's drafts are made. Personal beats tag,
        tag beats pool, pool beats the default; one for a specific year beats an every-year one. Write
        several for a tag and each person in it gets one, like the pool: the one they’ve gone longest
        without, and different ones for people in the tag where it can.
      </p>
      {holidayChoices?.length === 0 && noHolidays && <p className="note small">{noHolidays}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}
      {stale.length > 0 && (
        <div className="note actions">
          <span>{stale.length} unsent draft(s) were made before this change.</span>
          <button disabled={redraft.busy} onClick={redraftAll}>Redraft them</button>
          {redraft.error && <span className="error">{redraft.error}</span>}
        </div>
      )}
      {adding && <AddMessage holiday={holiday} contactId={contactId} tag={tag} choices={holidayChoices}
        onDone={(id, s) => changed(`Added message #${id}.`, s)} />}
      {importing && <ImportPool holiday={holiday} tag={tag} choices={holidayChoices} onDone={changed} />}

      {rows === null ? <p className="muted">Loading…</p>
        : rows.length === 0 ? <p className="muted">None yet: drafts use the default text.</p>
          : (
            <ul className="plain stack">
              {rows.map((m) => <MessageRow key={`${m.id}-${m.body}`} m={m}
                showHoliday={!holiday} onChanged={changed} />)}
            </ul>
          )}
    </section>
  )
}

function MessageRow({ m, showHoliday, onChanged }: {
  m: WrittenMessage; showHoliday: boolean; onChanged: (msg: string, stale?: number[]) => void
}) {
  const { run, busy, error } = useAction()
  const [editing, setEditing] = useState(false)
  const [body, setBody] = useState(m.body)
  const who = m.scope === 'personal'
    ? <Link to={`/contacts/${m.contact_id}`}>{m.contact}</Link>
    : m.scope === 'tag' ? <Link to={`/tags/${enc(m.tag ?? '')}`}>{m.tag}</Link> : 'pool'

  async function save(e: FormEvent) {
    e.preventDefault()
    const r = await run(() => patch<{ stale_drafts: number[] }>(`/messages/${m.id}`, { body }))
    if (r) onChanged(`Saved #${m.id}.`, r.stale_drafts)
  }

  async function remove() {
    if (!window.confirm(`Remove this message?\n\n${m.body}`)) return
    const r = await run(() => del<{ stale_drafts: number[] }>(`/messages/${m.id}`))
    if (r) onChanged(`Removed #${m.id}.`, r.stale_drafts)
  }

  return (
    <li className="occasion">
      <div className="occasion-main">
        <div className="grow-text">
          <div className="small muted">
            #{m.id} ·{' '}
            {showHoliday && <><Link to={`/holidays/${m.holiday_id}`}>{m.holiday}</Link> · </>}
            <span className="badge">{m.scope}</span> {who} · {m.year ?? 'every year'}
          </div>
          {!editing && <p className="body">{m.body}</p>}
        </div>
        {!editing && (
          <div className="actions">
            <button disabled={busy} onClick={() => setEditing(true)}>Edit</button>
            <button className="danger-quiet" disabled={busy} onClick={remove}>Remove</button>
          </div>
        )}
      </div>
      {editing && (
        <form className="stack" onSubmit={save}>
          <textarea aria-label="Message text" rows={2} value={body} onChange={(e) => setBody(e.target.value)} />
          <p className="muted small">Placeholders: {PLACEHOLDERS}</p>
          <div className="actions">
            <button className="primary" disabled={busy || !body.trim()}>Save</button>
            <button type="button" disabled={busy} onClick={() => { setEditing(false); setBody(m.body) }}>
              Cancel
            </button>
          </div>
        </form>
      )}
      {error && <p className="error">{error}</p>}
    </li>
  )
}

function AddMessage({ holiday, contactId, tag, choices, onDone }: {
  holiday?: { id: number; name: string }; contactId?: number; tag?: string
  choices?: { id: number; name: string }[]
  onDone: (id: number, stale: number[]) => void
}) {
  const { run, busy, error } = useAction()
  const fixedScope: Scope | null = contactId !== undefined ? 'personal' : tag ? 'tag' : null
  const [scope, setScope] = useState<Scope>(fixedScope ?? 'pool')
  const [holidayName, setHolidayName] = useState(holiday?.name ?? (choices?.length === 1 ? choices[0].name : ''))
  const [who, setWho] = useState('')
  const [year, setYear] = useState('')
  const [body, setBody] = useState('')
  const [holidays, setHolidays] = useState<Holiday[]>([])
  const [contacts, setContacts] = useState<Contact[]>([])
  const [tags, setTags] = useState<Tag[]>([])

  useEffect(() => {
    if (!holiday && !choices) get<Holiday[]>('/holidays').then(setHolidays).catch(() => {})
    if (!fixedScope) {
      get<Contact[]>('/contacts').then(setContacts).catch(() => {})
      get<Tag[]>('/tags').then(setTags).catch(() => {})
    }
  }, [holiday, fixedScope, choices])

  async function submit(e: FormEvent) {
    e.preventDefault()
    const payload: Record<string, unknown> = { holiday: holidayName, body,
      year: year ? Number(year) : null }
    if (scope === 'personal') payload.contact_id = contactId ?? Number(who)
    else if (scope === 'tag') payload.tag = tag ?? who
    else payload.pool = true
    const r = await run(() => post<{ id: number; stale_drafts: number[] }>('/messages', payload))
    if (r) onDone(r.id, r.stale_drafts)
  }

  return (
    <form className="stack edit-box" onSubmit={submit}>
      <div className="filters">
        {!holiday && (
          <div className="field">
            <label htmlFor="msg-holiday">Holiday</label>
            <select id="msg-holiday" required value={holidayName} onChange={(e) => setHolidayName(e.target.value)}>
              <option value="">Choose…</option>
              {(choices ?? holidays).map((h) => <option key={h.id} value={h.name}>{h.name}</option>)}
            </select>
          </div>
        )}
        {!fixedScope && (
          <div className="field">
            <label htmlFor="msg-scope">For</label>
            <select id="msg-scope" value={scope} onChange={(e) => { setScope(e.target.value as Scope); setWho('') }}>
              {(['pool', 'tag', 'personal'] as Scope[]).map((s) =>
                <option key={s} value={s}>{SCOPE_TEXT[s]}</option>)}
            </select>
          </div>
        )}
        {!fixedScope && scope === 'personal' && (
          <div className="field">
            <label htmlFor="msg-contact">Contact</label>
            <select id="msg-contact" required value={who} onChange={(e) => setWho(e.target.value)}>
              <option value="">Choose…</option>
              {contacts.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
        )}
        {!fixedScope && scope === 'tag' && (
          <div className="field">
            <label htmlFor="msg-tag">Tag</label>
            <select id="msg-tag" required value={who} onChange={(e) => setWho(e.target.value)}>
              <option value="">Choose…</option>
              {tags.map((t) => <option key={t.id} value={t.name}>{t.name}</option>)}
            </select>
          </div>
        )}
        <div className="field">
          <label htmlFor="msg-year">Year (empty = every year)</label>
          <input id="msg-year" type="number" min={2000} max={2100} value={year}
            onChange={(e) => setYear(e.target.value)} placeholder="every year" />
        </div>
      </div>
      <div className="field">
        <label htmlFor="msg-body">Message (placeholders: {PLACEHOLDERS})</label>
        <textarea id="msg-body" required rows={2} value={body} onChange={(e) => setBody(e.target.value)}
          placeholder="Merry Christmas, {first}!" />
      </div>
      {error && <p className="error">{error}</p>}
      <div className="actions"><button className="primary" disabled={busy || !body.trim()}>Add</button></div>
    </form>
  )
}

/** Several messages at once, one per line: for a holiday's pool or a tag's own messages.
 * On a holiday's page, `holiday` is fixed and you pick the pool or a tag; on a tag's page,
 * `tag` is fixed and you pick one of the holidays it gives (`choices`). */
function ImportPool({ holiday, tag, choices, onDone }: {
  holiday?: { id: number; name: string }; tag?: string; choices?: { id: number; name: string }[]
  onDone: (msg: string, stale: number[]) => void
}) {
  const { run, busy, error } = useAction()
  const [text, setText] = useState('')
  const [forTag, setForTag] = useState('')          // holiday page: '' = the pool
  const [holidayId, setHolidayId] = useState('')    // tag page
  const [tags, setTags] = useState<Tag[]>([])
  useEffect(() => {
    if (holiday && !tag) get<Tag[]>('/tags').then(setTags).catch(() => {})
  }, [holiday, tag])

  const onHoliday = holiday ?? choices?.find((h) => String(h.id) === holidayId)
  const who = tag ?? (forTag || null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!onHoliday) return
    const r = await run(() => post<{ added: { id: number }[]; skipped: number; stale_drafts: number[] }>(
      '/messages/import', { holiday: onHoliday.name, text, ...(who ? { tag: who } : {}) }))
    if (r) {
      onDone(`Added ${r.added.length} ${who ? `${who} message(s) for ${onHoliday.name}` : 'pool message(s)'}` +
        (r.skipped ? ` (${r.skipped} already there).` : '.'), r.stale_drafts)
    }
  }

  return (
    <form className="stack edit-box" onSubmit={submit}>
      {holiday && !tag && (
        <div className="field">
          <label htmlFor="import-for">For</label>
          <select id="import-for" value={forTag} onChange={(e) => setForTag(e.target.value)}>
            <option value="">The pool (anyone)</option>
            {tags.map((t) => <option key={t.id} value={t.name}>Everyone with {t.name}</option>)}
          </select>
        </div>
      )}
      {!holiday && (
        <div className="field">
          <label htmlFor="import-holiday">Holiday</label>
          <select id="import-holiday" required value={holidayId} onChange={(e) => setHolidayId(e.target.value)}>
            <option value="">Choose…</option>
            {(choices ?? []).map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
          </select>
        </div>
      )}
      <div className="field">
        <label htmlFor="pool-text">One message per line. Lines starting with # are ignored.</label>
        <textarea id="pool-text" rows={5} value={text} onChange={(e) => setText(e.target.value)}
          placeholder={'# Halloween pool\nHappy Halloween, {first}! 🎃\nSpooky greetings, {first}!'} />
      </div>
      {error && <p className="error">{error}</p>}
      {who && <p className="muted small">They become {who}’s messages{onHoliday ? ` for ${onHoliday.name}` : ''}: each
        person in it gets one, as with the pool.</p>}
      <div className="actions"><button className="primary" disabled={busy || !text.trim() || !onHoliday}>Import</button></div>
    </form>
  )
}
