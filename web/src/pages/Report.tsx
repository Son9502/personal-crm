import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get } from '../api.ts'
import Sparkline from '../components/Sparkline.tsx'
import { monthLabel } from '../dates.ts'
import { enc } from '../format.ts'
import type { Report as ReportData, ReportPerson, Tag, TagReport } from '../types.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'
import { fmtDateTime, fmtUtcDay } from '../prefs.ts'

type View = 'people' | 'tags'
type Sort = 'silence' | 'most' | 'least' | 'name'

function every(gap: number | null): string {
  if (!gap) return '–'
  return gap === 1 ? 'every day' : `every ${gap} days`
}

function ago(days: number | null): string {
  if (days === null) return 'never'
  if (days === 0) return 'today'
  return days === 1 ? 'yesterday' : `${days} days ago`
}

export default function Report() {
  const [months, setMonths] = useState(6)
  const [tag, setTag] = useState('')
  const [view, setView] = useState<View>('people')
  const [sort, setSort] = useState<Sort>('silence')
  const [quietOnly, setQuietOnly] = useState(false)
  const [slippingOnly, setSlippingOnly] = useState(false)
  const [data, setData] = useState<ReportData | null>(null)
  const [tagData, setTagData] = useState<TagReport | null>(null)
  const [tags, setTags] = useState<Tag[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { get<Tag[]>('/tags').then(setTags).catch(() => {}) }, [])

  useEffect(() => {
    const qs = new URLSearchParams({ months: String(months), sort })
    if (tag && view === 'people') qs.set('tag', tag)  // the tag filter is for the people view
    Promise.all([get<ReportData>(`/report?${qs}`), get<TagReport>(`/report/tags?months=${months}`)])
      .then(([r, t]) => { setData(r); setTagData(t); setError(null) })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load the report'))
  }, [months, tag, view, sort])

  // The server sorts; this only hides people you were in touch with when asked.
  const people = useMemo(
    () => (data?.people ?? []).filter((p: ReportPerson) =>
      (!quietOnly || !p.total) && (!slippingOnly || p.slipping)),
    [data, quietOnly, slippingOnly])

  const pagedPeople = usePaged(people, 'report-people', `${months}|${tag}|${sort}|${quietOnly}|${slippingOnly}`)
  /** The WhatsApp column only shows when some of the messages were on WhatsApp. */
  const hasWhatsApp = (data?.totals.whatsapp ?? 0) > 0
  /** The Calls column only shows when there are calls (this Mac's call history). */
  const hasCalls = (data?.totals.calls ?? 0) > 0
  const pagedTags = usePaged(tagData?.tags ?? [], 'report-tags', months)

  const sortText: Record<Sort, string> = {
    silence: 'Longest silence first', most: 'Most messages first',
    least: 'Fewest messages first', name: 'By name',
  }

  const range = data ? `${monthLabel(data.months[0], true)} to ${monthLabel(data.months.at(-1)!, true)}` : ''

  return (
    <main className="page wide">
      <div className="page-head">
        <div>
          <h1>Report</h1>
          <p className="muted">How often you're in touch, from your Messages history. Counts only, never text.</p>
        </div>
      </div>

      <div className="filters toolbar">
        <div className="field">
          <label htmlFor="rep-months">Period</label>
          <select id="rep-months" value={months} onChange={(e) => setMonths(Number(e.target.value))}>
            <option value={3}>Last 3 months</option>
            <option value={6}>Last 6 months</option>
            <option value={12}>Last 12 months</option>
            <option value={24}>Last 24 months</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="rep-view">Show</label>
          <select id="rep-view" value={view} onChange={(e) => setView(e.target.value as View)}>
            <option value="people">People</option>
            <option value="tags">Tags</option>
          </select>
        </div>
        {view === 'people' && (
          <>
            <div className="field">
              <label htmlFor="rep-tag">Tag</label>
              <select id="rep-tag" value={tag} onChange={(e) => setTag(e.target.value)}>
                <option value="">Everyone</option>
                {tags.map((t) => <option key={t.id} value={t.name}>{t.name}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="rep-sort">Sort</label>
              <select id="rep-sort" value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                <option value="silence">Longest silence</option>
                <option value="most">Most messages</option>
                <option value="least">Fewest messages</option>
                <option value="name">Name</option>
              </select>
            </div>
            <label className="check"><input type="checkbox" checked={quietOnly}
              onChange={(e) => setQuietOnly(e.target.checked)} />Only people I wasn't in touch with</label>
            <label className="check"><input type="checkbox" checked={slippingOnly}
              onChange={(e) => setSlippingOnly(e.target.checked)} />Only people who are slipping</label>
          </>
        )}
      </div>

      {error && <p className="error">{error}</p>}
      {data && data.last_synced && data.added_since_sync > 0 && (
        <p className="note">{data.added_since_sync} contact(s) added since the last sync show no
          activity yet. Run <code>crm sync-stats</code>, or wait for the morning run.</p>
      )}
      {data && !data.last_synced && (
        <p className="note">No Messages history yet. Run <code>crm sync-stats</code> in Terminal (needs Full
          Disk Access); the morning run keeps it current after that.</p>
      )}

      {data && (
        <div className="tiles">
          <div className="card tile"><div className="tile-value">{data.totals.in_touch}<span className="muted"> of {data.totals.contacts}</span></div>
            <div className="muted small">in touch{data.tag ? ` (${data.tag})` : ''}</div></div>
          <div className="card tile"><div className="tile-value">{data.totals.sent.toLocaleString()}</div>
            <div className="muted small">messages sent</div></div>
          <div className="card tile"><div className="tile-value">{data.totals.received.toLocaleString()}</div>
            <div className="muted small">messages received</div></div>
          <div className="card tile"><div className="tile-value">{data.totals.quiet}</div>
            <div className="muted small">not in touch at all</div></div>
        </div>
      )}

      {view === 'people' && data && (
        <section className="card">
          <p className="muted small">{range}. {sortText[sort]}. Trend: one column per month, the latest highlighted.
            {hasWhatsApp && ' Counts are Messages and WhatsApp together; the WhatsApp column says how many were WhatsApp.'}
            {hasCalls && ' Calls: phone and FaceTime calls that connected, either way; they count as being in touch.'}</p>
          <Pager paged={pagedPeople} noun="people" />
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr><th>Name</th><th>Tags</th><th className="num">Sent</th><th className="num">Received</th>
                  {hasWhatsApp && <th className="num" title="How many of the messages were on WhatsApp (the rest: Messages)">WhatsApp</th>}
                  {hasCalls && <th className="num" title="Phone and FaceTime calls that connected, either way">Calls</th>}
                  <th className="num">Months</th><th>Trend</th><th>Usually</th><th className="num" title="Share of conversations you started (last year)">You start</th><th>Last in touch</th></tr>
              </thead>
              <tbody>
                {pagedPeople.rows.map((p) => (
                  <tr key={p.id} className={p.total || p.calls ? '' : 'quiet'}>
                    <td><Link to={`/contacts/${p.id}`}>{p.name}</Link>
                      {p.latest_note && <div className="muted small clip" title={`${p.latest_note.day}: ${p.latest_note.body}`}>
                        {p.latest_note.body}</div>}</td>
                    <td>{p.tags.map((t) => <Link key={t} className="badge" to={`/tags/${enc(t)}`}>{t}</Link>)}</td>
                    <td className="num">{p.sent}</td>
                    <td className="num">{p.received}</td>
                    {hasWhatsApp && <td className="num muted">{p.whatsapp || '–'}</td>}
                    {hasCalls && <td className="num muted">{p.calls || '–'}</td>}
                    <td className="num">{p.active_months}/{data.months.length}</td>
                    <td><Sparkline values={p.trend} months={data.months} /></td>
                    <td className="muted" title={p.rhythm}>{every(p.usual_gap)}</td>
                    <td className="num muted">{p.you_start === null ? '–' : `${p.you_start}%`}</td>
                    <td title={p.last_contact ? fmtUtcDay(p.last_contact) : undefined}>
                      <span className="muted">{ago(p.days_since)}</span>
                      {p.slipping && <span className="badge warn" title={p.rhythm}>slipping</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {people.length === 0 && <p className="muted">Nobody here.</p>}
          <Pager paged={pagedPeople} noun="people" />
        </section>
      )}

      {view === 'tags' && tagData && (
        <section className="card">
          <p className="muted small">{range}.</p>
          <div className="table-scroll">
            <table className="data-table">
              <thead><tr><th>Tag</th><th className="num">In touch</th><th className="num">Last 30 days</th><th className="num">Sent</th>
                <th className="num">Received</th><th>Median gap</th><th>Slipping</th><th>Not in touch</th></tr></thead>
              <tbody>
                {pagedTags.rows.map((t) => (
                  <tr key={t.name}>
                    <td><Link to={`/tags/${enc(t.name)}`}>{t.name}</Link></td>
                    <td className="num">{t.in_touch}/{t.members}</td>
                    <td className="num">{t.reached_30d}/{t.members}</td>
                    <td className="num">{t.sent}</td>
                    <td className="num">{t.received}</td>
                    <td className="muted">{every(t.median_gap)}</td>
                    <td>{t.slipping.join(', ') || <span className="muted">—</span>}</td>
                    <td className="muted">{t.quiet.join(', ') || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {tagData.tags.length === 0 && <p className="muted">No tags yet.</p>}
          <Pager paged={pagedTags} noun="tags" />
        </section>
      )}

      {data?.last_synced && <p className="muted small">From Messages as of {fmtDateTime(data.last_synced)}.</p>}
    </main>
  )
}
