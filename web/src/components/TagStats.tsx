import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get } from '../api.ts'
import { enc, gapText } from '../format.ts'
import type { Report, TagReport } from '../types.ts'
import { MessagesChart } from './MonthlyChart.tsx'
import Pager from './Pager.tsx'
import { usePaged } from '../usePaged.ts'

const SPANS = [3, 6, 12] as const

/** A tag's own report: how in touch you are with its members, month by month and person
 *  by person (counts only, like the Report). */
export default function TagStats({ tag }: { tag: string }) {
  const [months, setMonths] = useState<number>(6)
  const [data, setData] = useState<Report | null>(null)
  const [summary, setSummary] = useState<TagReport['tags'][number] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    Promise.all([
      get<Report>(`/report?${new URLSearchParams({ tag, months: String(months), sort: 'most' })}`),
      get<TagReport>(`/report/tags?months=${months}`),
    ]).then(([r, t]) => {
      if (!live) return
      setData(r)
      setSummary(t.tags.find((x) => x.name.toLowerCase() === tag.toLowerCase()) ?? null)
      setError(null)
    }).catch((err) => { if (live) setError(err instanceof ApiError ? err.message : 'Could not load the report') })
    return () => { live = false }
  }, [tag, months])

  // every tag's report remembers one page size ("per page"); a new tag or period goes back to page 1
  const paged = usePaged(data?.people ?? [], 'tag-report', `${tag}|${months}`)

  if (error) return <section className="card"><p className="error">{error}</p></section>
  if (!data) return <section className="card"><p className="muted">Loading…</p></section>

  const t = data.totals
  const quiet = data.people.filter((p) => !p.total && !p.calls)
  return (
    <section className="stack" aria-label={`Report for ${tag}`}>
      <div className="section-head">
        <div className="seg" role="group" aria-label="Period">
          {SPANS.map((n) => (
            <button key={n} type="button" aria-pressed={months === n} className={months === n ? 'on' : ''}
              onClick={() => setMonths(n)}>{n} months</button>
          ))}
        </div>
        <Link to={`/report?tag=${enc(tag)}`} className="small">Open in the Report</Link>
      </div>
      {!data.last_synced ? (
        <p className="muted card">No Messages history yet: run <code>crm sync-stats</code> in Terminal.</p>
      ) : t.contacts === 0 ? (
        <p className="muted card">Nobody in {tag} yet.</p>
      ) : (
        <>
          <div className="stat-tiles">
            <div className="stat-tile">
              <span className="tile-label">In touch</span>
              <span className="tile-n">{t.in_touch}</span>
              <span className="tile-sub">of {t.contacts} in {months} months · {summary?.reached_30d ?? 0} in the last 30 days</span>
            </div>
            <div className="stat-tile">
              <span className="tile-label">Messages</span>
              <span className="tile-n">{t.sent + t.received}</span>
              <span className="tile-sub">{t.sent} sent · {t.received} received</span>
            </div>
            <div className="stat-tile">
              <span className="tile-label">Usual gap</span>
              <span className="tile-n">{summary?.median_gap ? gapText(summary.median_gap) : '–'}</span>
              <span className="tile-sub">the middle member’s</span>
            </div>
            <div className="stat-tile">
              <span className="tile-label">Slipping</span>
              <span className={`tile-n${t.slipping ? ' warn-text' : ''}`}>{t.slipping}</span>
              <span className="tile-sub">past their usual gap</span>
            </div>
          </div>

          <div className="card">
            <MessagesChart data={data.monthly} />
          </div>

          <div className="card stack">
            <h2>Members, most in touch first</h2>
            <Pager paged={paged} noun="members" />
            <div className="table-scroll">
              <table className="data-table">
                <thead><tr><th>Name</th><th>Messages</th><th>Last in touch</th><th>Usually</th><th /></tr></thead>
                <tbody>
                  {paged.rows.map((p) => (
                    <tr key={p.id}>
                      <td><Link to={`/contacts/${p.id}?tab=activity`}>{p.name}</Link></td>
                      <td>{p.total}{p.calls ? <span className="muted small"> · {p.calls} call{p.calls === 1 ? '' : 's'}</span> : null}</td>
                      <td>{p.days_since === null ? 'never' : p.days_since === 0 ? 'today' : `${gapText(p.days_since)} ago`}</td>
                      <td>{p.usual_gap ? `every ${gapText(p.usual_gap)}` : '–'}</td>
                      <td>{p.slipping && <span className="badge warn">slipping</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {quiet.length > 0 && <p className="small muted">Not in touch in the last {months} months: {quiet.map((p) => p.name).join(', ')}.</p>}
          </div>
        </>
      )}
    </section>
  )
}
