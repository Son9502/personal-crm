import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get } from '../api.ts'
import type { TimelineData, TimelineEntry, TimelineType } from '../types.ts'
import { usePaged } from '../usePaged.ts'
import { fmtClock, fmtDay } from '../prefs.ts'
import Pager from './Pager.tsx'

/** Each type's filter label and the mark shown beside it, in filter order. */
const TYPES: { key: TimelineType; label: string; mark: string }[] = [
  { key: 'event', label: 'Events', mark: '🎉' },
  { key: 'message', label: 'Messages from Carmen', mark: '✉️' },
  { key: 'note', label: 'Notes', mark: '📝' },
  { key: 'touch', label: 'Catch-ups', mark: '☕' },
  { key: 'call', label: 'Calls', mark: '📞' },
  { key: 'texts', label: 'Texting', mark: '💬' },
  { key: 'gift', label: 'Gifts', mark: '🎁' },
  { key: 'reminder', label: 'Reminders done', mark: '✅' },
  { key: 'milestone', label: 'Milestones', mark: '⭐' },
  { key: 'contact', label: 'Added & archived', mark: '👤' },
]
const MARKS = Object.fromEntries(TYPES.map((t) => [t.key, t.mark])) as Record<TimelineType, string>
const STORE = 'timeline:hidden'

function savedHidden(): TimelineType[] {
  try {
    const raw = JSON.parse(localStorage.getItem(STORE) ?? '[]')
    return Array.isArray(raw) ? raw.filter((k) => TYPES.some((t) => t.key === k)) : []
  } catch { return [] }
}

function monthName(month: string): string {
  const [y, m] = month.split('-').map(Number)
  return new Date(y, m - 1, 1).toLocaleString(undefined, { month: 'long', year: 'numeric' })
}

function when(x: TimelineEntry): string {
  if (x.type === 'texts' && x.month) return monthName(x.month)
  if (x.precision === 'year') return x.day.slice(0, 4)
  if (x.precision === 'month') return monthName(x.day.slice(0, 7))
  return x.time ? `${fmtDay(x.day)}, ${fmtClock(x.time)}` : fmtDay(x.day)
}

/** Everything about someone by date, newest first, with a filter per type and a search.
 *  The types you hide are remembered (on this browser) for every contact. */
export default function TimelineSection({ contactId }: { contactId: number }) {
  const [data, setData] = useState<TimelineData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [hidden, setHidden] = useState<TimelineType[]>(savedHidden)
  const [q, setQ] = useState('')

  useEffect(() => {
    let live = true
    get<TimelineData>(`/contacts/${contactId}/timeline`)
      .then((d) => { if (live) { setData(d); setError(null) } })
      .catch((err) => { if (live) setError(err instanceof ApiError ? err.message : 'Could not load the timeline') })
    return () => { live = false }
  }, [contactId])

  const shown = useMemo(() => {
    const words = q.trim().toLowerCase()
    return (data?.items ?? []).filter((x) => !hidden.includes(x.type)
      && (!words || `${x.title} ${x.body ?? ''}`.toLowerCase().includes(words)))
  }, [data, hidden, q])
  const paged = usePaged(shown, 'contact-timeline', `${contactId}|${hidden.join()}|${q}`)

  function remember(next: TimelineType[]) {
    setHidden(next)
    try { localStorage.setItem(STORE, JSON.stringify(next)) } catch { /* storage off */ }
  }

  const toggle = (key: TimelineType) =>
    remember(hidden.includes(key) ? hidden.filter((k) => k !== key) : [...hidden, key])

  if (error) return <section className="card"><p className="error">{error}</p></section>
  if (!data) return <section className="card"><p className="muted">Loading…</p></section>

  const present = TYPES.filter((t) => data.counts[t.key] > 0)

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>Timeline</h2>
        <span className="muted small">{data.items.length} thing{data.items.length === 1 ? '' : 's'}</span>
      </div>
      {data.items.length > 0 && (
        <>
          <div className="tl-filters" role="group" aria-label="Show on the timeline">
            {present.map((t) => {
              const on = !hidden.includes(t.key)
              return (
                <button key={t.key} type="button" className={`tl-filter${on ? ' on' : ''}`} aria-pressed={on}
                  onClick={() => toggle(t.key)}>
                  <span aria-hidden="true">{t.mark}</span> {t.label} <span className="muted">{data.counts[t.key]}</span>
                </button>
              )
            })}
            {hidden.length > 0 && <button type="button" className="link small" onClick={() => remember([])}>Show all</button>}
          </div>
          <label className="field">
            <span className="label">Search the timeline</span>
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Words in a note, message or gift"
              onKeyDown={(e) => { if (e.key === 'Enter') e.preventDefault() }} />
          </label>
        </>
      )}
      {data.items.length === 0 ? (
        <p className="muted">Nothing yet. Notes, catch-ups, events, calls, messages and gifts show up here as they happen.</p>
      ) : shown.length === 0 ? (
        <p className="muted">Nothing matches: try another search or <button type="button" className="link"
          onClick={() => { remember([]); setQ('') }}>show everything</button>.</p>
      ) : (
        <>
          <ol className="plain timeline">
            {paged.rows.map((x, i) => {
              const head = i === 0 || paged.rows[i - 1].day.slice(0, 4) !== x.day.slice(0, 4) ? x.day.slice(0, 4) : null
              return (
                <li key={`${x.type}-${x.id ?? x.day}-${i}`} className={`tl-item tl-${x.type}`}>
                  {head && <h3 className="tl-year">{head}</h3>}
                  <div className="tl-row">
                    <span className="tl-mark" aria-hidden="true">{MARKS[x.type]}</span>
                    <div className="tl-body">
                      <div className="meta">
                        <strong>{x.type === 'event' && x.id ? <Link to={`/events/${x.id}`}>{x.title}</Link> : x.title}</strong>
                        {x.type === 'message' && x.status && x.status !== 'sent' && (
                          <span className={`badge st-${x.status}`}>{x.status}</span>
                        )}
                        {x.attachment && <span className="badge">📎 {x.attachment}</span>}
                        {x.upcoming && <span className="badge">coming up</span>}
                        <span className="muted small">{when(x)}</span>
                      </div>
                      {x.body && <div className="tl-text">{x.body}</div>}
                      {x.type === 'message' && !x.body && x.attachment && (
                        <div className="muted small">Just the attachment</div>
                      )}
                    </div>
                  </div>
                </li>
              )
            })}
          </ol>
          <Pager paged={paged} noun="things" />
        </>
      )}
    </section>
  )
}
