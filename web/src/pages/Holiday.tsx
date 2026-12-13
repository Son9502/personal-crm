import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError, del, get, patch, post } from '../api.ts'
import MessagesSection from '../components/MessagesSection.tsx'
import { friendlyDay } from '../dates.ts'
import { describeChanges, enc } from '../format.ts'
import { addMinutes, fmtClock, prefs } from '../prefs.ts'
import type { HolidayDetail, Tag, TagChanges } from '../types.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'

/** Minutes a holiday's send time is spread over (0: all at once). */
function spreadOf(h: { send_at?: string | null; send_exact?: boolean }): number {
  return h.send_at && !h.send_exact ? Number(prefs().send_spread) || 0 : 0
}

export default function Holiday() {
  const id = Number(useParams().id)
  const navigate = useNavigate()
  const [h, setH] = useState<HolidayDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const removing = useAction()

  const load = useCallback(async () => {
    try {
      setH(await get<HolidayDetail>(`/holidays/${id}`))
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load this holiday')
    }
  }, [id])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const changed = (message?: string) => { setFlash(message || null); void load() }

  async function remove() {
    if (!h) return
    const n = h.contacts.length
    if (!window.confirm(n
      ? `${n} contact(s) have ${h.name}. Remove it from them too?\n\nTheir unsent messages for it are skipped; sent history is kept. Its written messages are deleted.`
      : `Remove ${h.name}? Its written messages are deleted too.`)) return
    const r = await removing.run(() => del(`/holidays/${id}?force=${n > 0}`))
    if (r) navigate('/holidays')
  }

  if (error && !h) return <main className="page"><p className="error">{error}</p><Link to="/holidays">All holidays</Link></main>
  if (!h) return <main className="page"><p className="muted">Loading…</p></main>

  const direct = h.contacts.filter((c) => c.source === 'direct')
  const viaTag = h.contacts.filter((c) => c.source === 'tag')

  return (
    <main className="page">
      <p className="small"><Link to="/holidays">← All holidays</Link></p>
      <div className="page-head">
        <div>
          <h1>{h.name} <span className="id-chip" title="Its id, for crm commands">#{h.id}</span></h1>
          <p className="muted">
            {h.when} · {h.next ? `next ${friendlyDay(h.next)}` : <span className="error">no date listed for the coming years</span>}
          </p>
        </div>
        <div className="actions">
          <button onClick={() => setEditing((v) => !v)}>{editing ? 'Cancel' : 'Edit'}</button>
          <button className="danger-quiet" disabled={removing.busy} onClick={remove}>Remove</button>
        </div>
      </div>
      {removing.error && <p className="error">{removing.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      {editing ? <EditHoliday h={h} onSaved={(m) => { setEditing(false); changed(m) }} /> : (
        <section className="card facts small">
          <div><span className="muted">Greeting</span> {h.greeting ?? `Happy ${h.name}`}
            {!h.greeting && <span className="muted"> (default)</span>}</div>
          <div><span className="muted">Drafted</span> {h.lead_days} day(s) ahead</div>
          <div><span className="muted">Sent</span> {h.send_at
            ? spreadOf(h)
              ? <>between {fmtClock(h.send_at)} and {fmtClock(addMinutes(h.send_at, spreadOf(h)))} on the day,
                each person at their own minute (their time, for people with a time zone)</>
              : <>at {fmtClock(h.send_at)} on the day, all at once (their time, for people with a time zone)</>
            : 'at your daily run time'}</div>
          {h.wake_command && (
            <div className="stack">
              <span className="muted">If your Mac might be asleep then, wake it 5 minutes before: run this once in
                Terminal (it asks your password; Carmen never runs it for you)</span>
              <code className="cmd">{h.wake_command}</code>
            </div>
          )}
          {h.rule === 'listed' && (
            <div><span className="muted">Listed dates</span> {h.listed_dates.length
              ? h.listed_dates.join(', ') : 'none yet'}</div>
          )}
        </section>
      )}

      <div className="stack section-gap">
        <TagsGiving h={h} onChanged={changed} />

        <section className="card stack">
          <h2>Who gets it ({h.contacts.length})</h2>
          {h.contacts.length === 0 && <p className="muted">Nobody yet. Give it to a tag above, or add it on a contact's page.</p>}
          {direct.length > 0 && (
            <div className="small"><span className="muted">Directly: </span>
              {direct.map((c, i) => <span key={c.contact_id}>{i > 0 && ', '}
                <Link to={`/contacts/${c.contact_id}`}>{c.name}</Link></span>)}
            </div>
          )}
          {viaTag.length > 0 && <ViaTag h={h} people={viaTag} onChanged={changed} />}
          {h.excluded.length > 0 && <Excluded h={h} onChanged={changed} />}
        </section>

        <MessagesSection holiday={{ id: h.id, name: h.name }} allowImport />
      </div>
    </main>
  )
}

function TagsGiving({ h, onChanged }: { h: HolidayDetail; onChanged: (m?: string) => void }) {
  const { run, busy, error } = useAction()
  const [all, setAll] = useState<Tag[]>([])
  const [pick, setPick] = useState('')
  const [newTag, setNewTag] = useState('')
  useEffect(() => { get<Tag[]>('/tags').then(setAll).catch(() => {}) }, [h.tags.length])
  const available = all.filter((t) => !h.tags.includes(t.name))

  async function assign(e: FormEvent) {
    e.preventDefault()
    const name = pick || newTag.trim()
    if (!name) return
    const r = await run(() => post<TagChanges>(`/holidays/${h.id}/tags`, { tags: [name] }))
    if (r) { setPick(''); setNewTag(''); onChanged(`Given to ${name}. ${describeChanges(r)}`) }
  }

  async function unassign(tag: string) {
    if (!window.confirm(`Stop giving ${h.name} to everyone tagged ${tag}?\n\nPeople who also have it directly or through another tag keep it.`)) return
    const r = await run(() => del<TagChanges>(`/holidays/${h.id}/tags/${enc(tag)}`))
    if (r) onChanged(`No longer given to ${tag}. ${describeChanges(r)}`)
  }

  return (
    <section className="card stack">
      <h2>Given to tags</h2>
      <p className="muted small">Everyone with one of these tags gets {h.name}, including people tagged later.</p>
      <div className="row-meta">
        {h.tags.length === 0 && <span className="muted small">No tags yet.</span>}
        {h.tags.map((t) => (
          <span key={t} className="chip">
            <Link to={`/tags/${enc(t)}`}>{t}</Link>
            <button className="link" aria-label={`Stop giving to ${t}`} disabled={busy} onClick={() => unassign(t)}>×</button>
          </span>
        ))}
      </div>
      <form className="filters" onSubmit={assign}>
        <div className="field">
          <label htmlFor="give-tag">Give to tag</label>
          <select id="give-tag" value={pick} onChange={(e) => { setPick(e.target.value); setNewTag('') }}>
            <option value="">Choose…</option>
            {available.map((t) => <option key={t.id} value={t.name}>{t.name} ({t.members})</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="give-new">or a new tag</label>
          <input id="give-new" value={newTag} disabled={!!pick} onChange={(e) => setNewTag(e.target.value)} placeholder="e.g. cousins" />
        </div>
        <button className="primary" disabled={busy || !(pick || newTag.trim())}>Give</button>
      </form>
      {error && <p className="error">{error}</p>}
    </section>
  )
}

function ViaTag({ h, people, onChanged }: {
  h: HolidayDetail; people: HolidayDetail['contacts']; onChanged: (m?: string) => void
}) {
  const { run, busy, error } = useAction()
  const paged = usePaged(people, 'holiday-people')
  async function exclude(c: HolidayDetail['contacts'][number]) {
    if (!window.confirm(`Stop ${h.name} for ${c.name}?\n\nTheir tags won't give it back until you include them again.`)) return
    const r = await run(() => post(`/holidays/${h.id}/exclusions`, { contact_id: c.contact_id }))
    if (r) onChanged(`${c.name} no longer gets ${h.name}.`)
  }
  return (
    <div className="stack small">
      <span className="muted">Through a tag:</span>
      <ul className="plain chips">
        {paged.rows.map((c) => (
          <li key={c.contact_id} className="chip">
            <Link to={`/contacts/${c.contact_id}`}>{c.name}</Link>
            <button className="link" disabled={busy} aria-label={`Exclude ${c.name}`} title="Exclude"
              onClick={() => exclude(c)}>×</button>
          </li>
        ))}
      </ul>
      <Pager paged={paged} noun="people" />
      {error && <p className="error">{error}</p>}
    </div>
  )
}

function Excluded({ h, onChanged }: { h: HolidayDetail; onChanged: (m?: string) => void }) {
  const { run, busy, error } = useAction()
  async function include(c: { id: number; name: string }) {
    const r = await run(() => del(`/holidays/${h.id}/exclusions/${c.id}`))
    if (r) onChanged(`${c.name} is included again.`)
  }
  return (
    <div className="stack small">
      <span className="muted">Excluded (their tags would give it, but you said no):</span>
      <ul className="plain chips">
        {h.excluded.map((c) => (
          <li key={c.id} className="chip">
            <Link to={`/contacts/${c.id}`}>{c.name}</Link>
            <button className="link" disabled={busy} onClick={() => include(c)}>Include</button>
          </li>
        ))}
      </ul>
      {error && <p className="error">{error}</p>}
    </div>
  )
}

function EditHoliday({ h, onSaved }: { h: HolidayDetail; onSaved: (m?: string) => void }) {
  const { run, busy, error } = useAction()
  const [name, setName] = useState(h.name)
  const [greeting, setGreeting] = useState(h.greeting ?? '')
  const [lead, setLead] = useState(String(h.lead_days))
  const [sendAt, setSendAt] = useState(h.send_at ?? '')
  const [exact, setExact] = useState(Boolean(h.send_exact))
  const spread = Number(prefs().send_spread) || 0
  const [newDate, setNewDate] = useState('')
  const [addDates, setAddDates] = useState('')
  const [removeYears, setRemoveYears] = useState<number[]>([])

  async function submit(e: FormEvent) {
    e.preventDefault()
    const body: Record<string, unknown> = {}
    if (name !== h.name) body.name = name
    if (greeting !== (h.greeting ?? '')) body.greeting = greeting
    if (Number(lead) !== h.lead_days) body.lead_days = Number(lead)
    if (sendAt !== (h.send_at ?? '')) body.send_at = sendAt || 'default'
    if (exact !== Boolean(h.send_exact)) body.send_exact = exact
    const when = newDate.trim()
    if (when) {
      if (/^\d{1,2}-\d{1,2}$/.test(when)) body.date = when
      else if (when.toLowerCase() === 'listed') body.listed = true
      else body.rule = when
    }
    const dates = addDates.split(/[\s,]+/).filter(Boolean)
    if (dates.length) body.add_dates = dates
    if (removeYears.length) body.remove_years = removeYears
    if (Object.keys(body).length === 0) { onSaved(); return }
    const r = await run(() => patch<{ skipped_messages: number }>(`/holidays/${h.id}`, body))
    if (r) onSaved(r.skipped_messages
      ? `Saved. ${r.skipped_messages} pending message(s) were for the old date and were skipped; Check for new drafts makes new ones.`
      : 'Saved.')
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="eh-name">Name</label>
          <input id="eh-name" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="eh-lead">Days ahead</label>
          <input id="eh-lead" type="number" min={0} max={365} value={lead} onChange={(e) => setLead(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="eh-at">Send at (empty = daily run time)</label>
          <input id="eh-at" type="time" value={sendAt} onChange={(e) => setSendAt(e.target.value)} />
        </div>
      </div>
      {sendAt && spread > 0 && (
        <label className="check">
          <input type="checkbox" checked={exact} onChange={(e) => setExact(e.target.checked)} />
          All at exactly {fmtClock(sendAt)} (otherwise spread over {spread} minutes, like the daily run)
        </label>
      )}
      <p className="muted small">A send time is for holidays where the moment matters, like New Year's at midnight
        or Christmas in the evening. It goes then even late at night, and the Mac is kept awake while the messages
        go out. If the Mac was asleep and misses its time by over 3 hours, a message goes at the next daily run
        instead.</p>
      <div className="field">
        <label htmlFor="eh-greet">Greeting (empty = “Happy {h.name}”)</label>
        <input id="eh-greet" value={greeting} onChange={(e) => setGreeting(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="eh-date">
          Change the date rule (now: {h.when}). MM-DD, a rule like “4th thu nov”, or “listed” for a date per year
        </label>
        <input id="eh-date" value={newDate} onChange={(e) => setNewDate(e.target.value)} placeholder="leave empty to keep" />
      </div>
      {(h.rule === 'listed' || newDate.trim().toLowerCase() === 'listed') && (
        <>
          <div className="field">
            <label htmlFor="eh-add">Add dates (YYYY-MM-DD, separated by commas or spaces)</label>
            <input id="eh-add" value={addDates} onChange={(e) => setAddDates(e.target.value)} placeholder="2031-04-13" />
          </div>
          {h.listed_dates.length > 0 && (
            <fieldset className="plain-fieldset">
              <legend className="muted small">Remove years</legend>
              <div className="row-meta">
                {h.listed_dates.map((d) => {
                  const y = Number(d.slice(0, 4))
                  return (
                    <label key={d} className="check">
                      <input type="checkbox" checked={removeYears.includes(y)}
                        onChange={(e) => setRemoveYears((ys) => e.target.checked ? [...ys, y] : ys.filter((v) => v !== y))} />
                      {d}
                    </label>
                  )
                })}
              </div>
            </fieldset>
          )}
        </>
      )}
      <p className="muted small">Changing the date or days ahead applies to everyone who gets it.</p>
      {error && <p className="error">{error}</p>}
      <div className="actions"><button className="primary" disabled={busy}>Save</button></div>
    </form>
  )
}

