import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import { friendlyDay } from '../dates.ts'
import type { Holiday } from '../types.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'

type Sort = 'date' | 'name'

export default function Holidays() {
  const [rows, setRows] = useState<Holiday[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sort, setSort] = useState<Sort>('date')
  const [adding, setAdding] = useState(false)
  const [selecting, setSelecting] = useState(false)
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [flash, setFlash] = useState<string | null>(null)
  const removing = useAction()

  const load = () => get<Holiday[]>('/holidays').then(setRows)
    .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load holidays'))
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [])

  async function removePicked() {
    const chosen = (rows ?? []).filter((h) => picked.has(h.id))
    const people = chosen.reduce((n, h) => n + (h.contacts ?? 0), 0)
    const who = people
      ? ` ${people} contact(s) have them: they're taken off, and unsent messages for them are skipped (sent history is kept).`
      : ''
    if (!window.confirm(`Delete ${chosen.length} holiday(s)?${who}\n\n${chosen.map((h) => h.name).join(', ')}`)) return
    const r = await removing.run(() => post<{ deleted: number }>('/holidays/delete', { ids: chosen.map((h) => h.id) }))
    if (r) { setFlash(`Deleted ${r.deleted} holiday(s).`); setPicked(new Set()); setSelecting(false); void load() }
  }

  const shown = useMemo(() => {
    const list = [...(rows ?? [])]
    if (sort === 'date') list.sort((a, b) => (a.next ?? '9999').localeCompare(b.next ?? '9999'))
    else list.sort((a, b) => a.name.localeCompare(b.name))
    return list
  }, [rows, sort])

  const paged = usePaged(shown, 'holidays', sort)

  return (
    <main className="page">
      <div className="page-head">
        <h1>Holidays</h1>
        <div className="actions">
          <div className="field inline">
            <label htmlFor="hol-sort">Sort</label>
            <select id="hol-sort" value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
              <option value="date">Next date</option>
              <option value="name">Name</option>
            </select>
          </div>
          <button onClick={() => { setSelecting((v) => !v); setPicked(new Set()) }}>
            {selecting ? 'Done' : 'Delete several…'}</button>
          <button className="primary" onClick={() => setAdding((v) => !v)}>
            {adding ? 'Cancel' : 'Add holiday'}
          </button>
        </div>
      </div>
      {adding && <AddHoliday />}
      {selecting && (
        <div className="card actions small">
          <span>{picked.size} picked</span>
          <button className="link" onClick={() => setPicked(new Set(shown.map((h) => h.id)))}>Select all</button>
          <button className="link" onClick={() => setPicked(new Set())}>Select none</button>
          <button className="danger-quiet" disabled={!picked.size || removing.busy} onClick={removePicked}>
            Delete {picked.size || ''}</button>
        </div>
      )}
      {removing.error && <p className="error">{removing.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}
      {error && <p className="error">{error}</p>}
      {rows === null && !error && <p className="muted">Loading…</p>}
      <Pager paged={paged} noun="holidays" />
      <ul className="contact-list">
        {paged.rows.map((h) => (
          <li key={h.id} className={selecting ? 'pick-row' : undefined}>
            {selecting && (
              <input type="checkbox" aria-label={`Pick ${h.name}`} checked={picked.has(h.id)}
                onChange={(e) => setPicked((prev) => {
                  const next = new Set(prev)
                  if (e.target.checked) next.add(h.id); else next.delete(h.id)
                  return next
                })} />
            )}
            <Link to={`/holidays/${h.id}`} className="card contact-row">
              <div>
                <strong>{h.name}</strong> <span className="id-chip" title="Its id, for crm commands">#{h.id}</span>
                <div className="muted small">{h.when}</div>
              </div>
              <div className="row-meta small">
                {h.tags.map((t) => <span key={t} className="badge">{t}</span>)}
                <span className="muted">{h.contacts} contact(s)</span>
                <span className={h.next ? 'muted' : 'error'}>
                  {h.next ? `next ${friendlyDay(h.next)}` : 'no date listed: add one'}
                </span>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  )
}

type RuleKind = 'fixed' | 'weekday' | 'listed'

function AddHoliday() {
  const navigate = useNavigate()
  const { run, busy, error } = useAction()
  const [name, setName] = useState('')
  const [kind, setKind] = useState<RuleKind>('fixed')
  const [when, setWhen] = useState('')
  const [greeting, setGreeting] = useState('')
  const [lead, setLead] = useState('3')

  async function submit(e: FormEvent) {
    e.preventDefault()
    const body: Record<string, unknown> = { name, greeting: greeting || null, lead_days: Number(lead) }
    if (kind === 'fixed') body.date = when
    else if (kind === 'weekday') body.rule = when
    else body.listed = when.split(/[\s,]+/).filter(Boolean)
    const made = await run(() => post<Holiday>('/holidays', body))
    if (made) navigate(`/holidays/${made.id}`)
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <h2>New holiday</h2>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="nh-name">Name</label>
          <input id="nh-name" required value={name} onChange={(e) => setName(e.target.value)} placeholder="Diwali" />
        </div>
        <div className="field">
          <label htmlFor="nh-kind">Date rule</label>
          <select id="nh-kind" value={kind} onChange={(e) => { setKind(e.target.value as RuleKind); setWhen('') }}>
            <option value="fixed">Same date every year</option>
            <option value="weekday">A weekday of a month</option>
            <option value="listed">Different date each year</option>
          </select>
        </div>
      </div>
      <div className="field">
        <label htmlFor="nh-when">
          {kind === 'fixed' ? 'Date (MM-DD)' : kind === 'weekday'
            ? 'Rule, e.g. "2nd sun may" or "last monday of may"'
            : 'Dates (YYYY-MM-DD, separated by commas or spaces; you can add more later)'}
        </label>
        <input id="nh-when" required={kind !== 'listed'} value={when} onChange={(e) => setWhen(e.target.value)}
          placeholder={kind === 'fixed' ? '03-14' : kind === 'weekday' ? '4th thu nov' : '2026-11-08, 2027-10-29'} />
      </div>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="nh-greet">Greeting (optional; default “Happy {name || '<name>'}”)</label>
          <input id="nh-greet" value={greeting} onChange={(e) => setGreeting(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="nh-lead">Days ahead</label>
          <input id="nh-lead" type="number" min={0} max={365} value={lead} onChange={(e) => setLead(e.target.value)} />
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="actions"><button className="primary" disabled={busy}>Add</button></div>
    </form>
  )
}
