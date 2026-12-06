import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get } from '../api.ts'
import type { RecentNotes as RecentNotesData } from '../types.ts'
import { fmtDay } from '../prefs.ts'

const PAGE = 20

/** Notes across everyone, newest first, with a search over the text and the name.
 *  Editing stays on the person's page. */
export default function RecentNotes() {
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(PAGE)
  const [data, setData] = useState<RecentNotesData | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Search once typing pauses, from the first page again.
  useEffect(() => {
    const t = setTimeout(() => { setQuery(search.trim()); setLimit(PAGE) }, 250)
    return () => clearTimeout(t)
  }, [search])

  useEffect(() => {
    let stale = false
    const q = new URLSearchParams({ limit: String(limit) })
    if (query) q.set('q', query)
    get<RecentNotesData>(`/notes?${q}`)
      .then((d) => { if (!stale) { setData(d); setError(null) } })
      .catch((err) => { if (!stale) setError(err instanceof ApiError ? err.message : 'Could not load notes') })
    return () => { stale = true }
  }, [query, limit])

  const rows = data?.rows ?? []
  return (
    <section className="card stack section-gap">
      <div className="section-head">
        <h2>Notes</h2>
        {data && data.total > 0 && <span className="muted small">{data.total} {query ? 'found' : 'in all'}</span>}
      </div>
      <div className="field">
        <label htmlFor="notes-search" className="visually-hidden">Search notes</label>
        <input id="notes-search" type="search" placeholder="Search notes or names" value={search}
          onChange={(e) => setSearch(e.target.value)} />
      </div>
      {error && <p className="error">{error}</p>}
      {data && rows.length === 0 && (
        <p className="muted">{query ? `No notes match “${query}”.` : 'No notes yet.'}</p>
      )}
      {rows.length > 0 && (
        <ul className="plain timeline">
          {rows.map((n) => (
            <li key={n.id}>
              <span className="muted small timeline-day">{fmtDay(n.day)}</span>
              <span className="grow"><Link to={`/contacts/${n.contact_id}`}><strong>{n.name}</strong></Link> {n.body}</span>
            </li>
          ))}
        </ul>
      )}
      {data && data.total > rows.length && (
        <div className="actions small">
          <button onClick={() => setLimit((l) => l + PAGE)}>Show more ({data.total - rows.length} left)</button>
        </div>
      )}
      <p className="muted small">Add one from a person’s page, or text <code>note Name: …</code> in reply to the digest.</p>
    </section>
  )
}
