import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import { daysFromToday, friendlyDay, todayIso } from '../dates.ts'
import { fmtClock, fmtDay } from '../prefs.ts'
import type { Holiday } from '../types.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'

type Sort = 'date' | 'name'
const SOON_DAYS = 60   // within this many days: a card of its own

/** Who gets it: "9 people · tags family, close-friends", or "Nobody yet". */
function whoGets(h: Holiday): string {
  const n = h.contacts ?? 0
  const people = n === 0 ? 'Nobody yet' : `${n} ${n === 1 ? 'person' : 'people'}`
  return h.tags.length ? `${people} · ${h.tags.length === 1 ? 'tag' : 'tags'} ${h.tags.join(', ')}` : people
}

/** The day as a little calendar page: "DEC" over "25". */
function DayBadge({ day }: { day: string }) {
  const [y, m, d] = day.split('-').map(Number)
  return (
    <span className="day-badge holiday" aria-hidden="true">
      <span className="day-badge-mon">{new Date(y, m - 1, d).toLocaleDateString(undefined, { month: 'short' })}</span>
      <span className="day-badge-day">{d}</span>
    </span>
  )
}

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

  const isSoon = (h: Holiday) => Boolean(h.next && daysFromToday(h.next) >= 0 && daysFromToday(h.next) <= SOON_DAYS)
  const soon = sort === 'date' && !selecting ? shown.filter(isSoon) : []
  const later = sort === 'date' && !selecting ? shown.filter((h) => !isSoon(h)) : shown
  const paged = usePaged(later, 'holidays', `${sort}|${selecting}`)

  return (
    <main className="page page-wide">
      <div className="page-head">
        <div>
          <h1>Holidays</h1>
          <p className="muted">Who gets a message on each one, and when it goes.</p>
        </div>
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
      {sort === 'date' && !selecting && soon.length > 0 && <>
        <h2 className="section-label">Coming up</h2>
        <ul className="plain stack">
          {soon.map((h) => (
            <li key={h.id}>
              <Link to={`/holidays/${h.id}`} className="card holiday-card">
                <DayBadge day={h.next!} />
                <span className="holiday-card-main">
                  <span className="holiday-card-head">
                    <strong>{h.name}</strong>
                    <span className="small muted">{friendlyDay(h.next!)}</span>
                  </span>
                  <span className="small">{whoGets(h)}</span>
                  <span className="small muted">Drafted {h.lead_days} {h.lead_days === 1 ? 'day' : 'days'} ahead
                    {h.send_at ? ` · sends at ${fmtClock(h.send_at)}${h.send_exact ? '' : ' (spread out)'}` : ' · sends at the daily run'}
                    {h.greeting ? ` · “${h.greeting}”` : ''}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
        {later.length > 0 && <h2 className="section-label">Later</h2>}
      </>}
      <Pager paged={paged} noun="holidays" />
      {paged.rows.length > 0 && (
        <div className="card table-card">
          <table className="data-table holiday-table">
            <tbody>
              {paged.rows.map((h) => (
                <tr key={h.id}>
                  {selecting && (
                    <td className="ct-check"><input type="checkbox" aria-label={`Pick ${h.name}`} checked={picked.has(h.id)}
                      onChange={(e) => setPicked((prev) => {
                        const next = new Set(prev)
                        if (e.target.checked) next.add(h.id); else next.delete(h.id)
                        return next
                      })} /></td>
                  )}
                  <td className="holiday-date">{h.next ? fmtDay(h.next, h.next.slice(0, 4) !== todayIso().slice(0, 4))
                    : <span className="error">no date</span>}</td>
                  <td><Link to={`/holidays/${h.id}`}><strong>{h.name}</strong></Link>
                    <div className="small muted">{h.when}</div></td>
                  <td className="small">{whoGets(h)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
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
