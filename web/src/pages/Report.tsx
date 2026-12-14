import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, get } from '../api.ts'
import Sparkline from '../components/Sparkline.tsx'
import { CallsChart, MessagesChart } from '../components/MonthlyChart.tsx'
import ComparePeople from '../components/ComparePeople.tsx'
import { ChannelSplit, TagBars } from '../components/ExtraCharts.tsx'
import { monthLabel } from '../dates.ts'
import { enc } from '../format.ts'
import type { Report as ReportData, ReportPerson, Tag, TagReport } from '../types.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'
import { fmtDateTime, fmtUtcDay } from '../prefs.ts'

type View = 'people' | 'tags'
type Col = 'name' | 'tags' | 'sent' | 'received' | 'whatsapp' | 'calls' | 'months' | 'trend' | 'usually'
  | 'you_start' | 'last'

/** What each column sorts by. Missing values (never, –) always go last. */
const SORT_VALUE: Record<Col, (p: ReportPerson) => number | string | null> = {
  name: (p) => p.name.toLowerCase(),
  tags: (p) => (p.tags[0] ?? '').toLowerCase() || null,
  sent: (p) => p.sent, received: (p) => p.received, whatsapp: (p) => p.whatsapp, calls: (p) => p.calls,
  months: (p) => p.active_months,
  trend: (p) => p.trend.at(-1) ?? 0,
  usually: (p) => p.usual_gap,
  you_start: (p) => p.you_start,
  last: (p) => (p.days_since === null ? Number.POSITIVE_INFINITY : p.days_since),
}
/** The direction a column sorts in first: biggest numbers first, names A-Z, longest silence first. */
const FIRST_DIR: Record<Col, 1 | -1> = {
  name: 1, tags: 1, sent: -1, received: -1, whatsapp: -1, calls: -1, months: -1, trend: -1, usually: 1,
  you_start: -1, last: -1,
}
const COL_TEXT: Record<Col, string> = {
  name: 'name', tags: 'tag', sent: 'messages sent', received: 'messages received', whatsapp: 'WhatsApp',
  calls: 'calls', months: 'active months', trend: 'this month', usually: 'usual gap', you_start: 'who starts',
  last: 'last in touch',
}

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
  const [params] = useSearchParams()
  // ?compare=4,9: open on the graph with these people side by side (from a contact's page)
  const [compareIds] = useState(() => (params.get('compare') ?? '').split(',').map(Number).filter((n) => n > 0).slice(0, 3))
  const [months, setMonths] = useState(compareIds.length ? 12 : 6)
  const [tag, setTag] = useState('')
  const [view, setView] = useState<View>('people')
  const [col, setCol] = useState<Col>('last')
  const [dir, setDir] = useState<1 | -1>(-1)
  const [shape, setShape] = useState<'table' | 'graph'>(compareIds.length ? 'graph' : 'table')
  const [quietOnly, setQuietOnly] = useState(false)
  const [slippingOnly, setSlippingOnly] = useState(false)
  const [data, setData] = useState<ReportData | null>(null)
  const [tagData, setTagData] = useState<TagReport | null>(null)
  const [tags, setTags] = useState<Tag[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { get<Tag[]>('/tags').then(setTags).catch(() => {}) }, [])

  useEffect(() => {
    const qs = new URLSearchParams({ months: String(months) })
    if (tag && view === 'people') qs.set('tag', tag)  // the tag filter is for the people view
    Promise.all([get<ReportData>(`/report?${qs}`), get<TagReport>(`/report/tags?months=${months}`)])
      .then(([r, t]) => { setData(r); setTagData(t); setError(null) })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load the report'))
  }, [months, tag, view])

  // Filtered, then sorted by the column you clicked (click again to reverse).
  const people = useMemo(() => {
    const value = SORT_VALUE[col]
    const rows = (data?.people ?? []).filter((p: ReportPerson) =>
      (!quietOnly || !p.total) && (!slippingOnly || p.slipping))
    return [...rows].sort((a, b) => {
      const va = value(a), vb = value(b)
      if (va === null || vb === null) return va === vb ? a.name.localeCompare(b.name) : va === null ? 1 : -1
      const c = va < vb ? -1 : va > vb ? 1 : 0
      return c * dir || a.name.localeCompare(b.name)
    })
  }, [data, quietOnly, slippingOnly, col, dir])

  function sortBy(c: Col) {
    if (c === col) setDir((d) => (d === 1 ? -1 : 1))
    else { setCol(c); setDir(FIRST_DIR[c]) }
  }

  /** A column header you can click to sort by. */
  function th(c: Col, children: string, num = false, title?: string) {
    const on = c === col
    return (
      <th key={c} className={num ? 'num' : undefined} title={title}
        aria-sort={on ? (dir === 1 ? 'ascending' : 'descending') : 'none'}>
        <button type="button" className={on ? 'th-sort on' : 'th-sort'} onClick={() => sortBy(c)}>
          {children}<span aria-hidden="true">{on ? (dir === 1 ? ' ▲' : ' ▼') : ''}</span>
        </button>
      </th>
    )
  }

  const pagedPeople = usePaged(people, 'report-people', `${months}|${tag}|${col}|${dir}|${quietOnly}|${slippingOnly}`)
  /** The WhatsApp column only shows when some of the messages were on WhatsApp. */
  const hasWhatsApp = (data?.totals.whatsapp ?? 0) > 0
  /** The Calls column only shows when there are calls (this Mac's call history). */
  const hasCalls = (data?.totals.calls ?? 0) > 0
  const pagedTags = usePaged(tagData?.tags ?? [], 'report-tags', months)

  const sortText = `Sorted by ${COL_TEXT[col]}${dir === FIRST_DIR[col] ? '' : ' (reversed)'}: click a column to sort`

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
          <span className="label" id="rep-view">Show</span>
          <div className="seg" role="group" aria-labelledby="rep-view">
            {([['people', 'People'], ['tags', 'By tag']] as const).map(([k, l]) => (
              <button key={k} type="button" className={view === k ? 'on' : ''} aria-pressed={view === k}
                onClick={() => setView(k)}>{l}</button>
            ))}
          </div>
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
              <span className="label">See it as</span>
              <div className="seg" role="group" aria-label="See it as">
                <button type="button" className={shape === 'table' ? 'on' : ''} aria-pressed={shape === 'table'}
                  onClick={() => setShape('table')}>Table</button>
                <button type="button" className={shape === 'graph' ? 'on' : ''} aria-pressed={shape === 'graph'}
                  onClick={() => setShape('graph')}>Graph</button>
              </div>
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
      {data && data.averages.sent_per_month !== null && (
        <div className="tiles section-gap">
          <div className="card tile"><div className="tile-value">{data.averages.you_start ?? '–'}{data.averages.you_start !== null && '%'}</div>
            <div className="muted small">of conversations you start, on average</div></div>
          <div className="card tile"><div className="tile-value">{data.averages.sent_per_month}</div>
            <div className="muted small">messages sent a month, per person</div></div>
          <div className="card tile"><div className="tile-value">{data.averages.received_per_month}</div>
            <div className="muted small">messages received a month, per person</div></div>
          {hasCalls && (
            <div className="card tile"><div className="tile-value">{data.averages.calls_per_month}</div>
              <div className="muted small">calls a month, per person</div></div>
          )}
        </div>
      )}
      {data && data.averages.sent_per_month !== null && (
        <p className="muted small">Averages are over the {data.totals.in_touch} people you were in touch with in
          this period{data.tag ? ` (${data.tag})` : ''}.</p>
      )}

      {view === 'people' && data && shape === 'graph' && (
        <section className="card stack">
          <p className="muted small">{range}{data.tag ? `, ${data.tag}` : ', everyone'}. Hover a month for its numbers;
            the table has every person.</p>
          <ChannelSplit total={data.totals.sent + data.totals.received} whatsapp={data.totals.whatsapp}
            calls={data.totals.calls} scope={data.tag ? ` (${data.tag})` : ''} />
          <MessagesChart data={data.monthly} />
          {hasCalls && <CallsChart data={data.monthly} />}
        </section>
      )}

      {view === 'people' && data && shape === 'table' && (
        <section className="card">
          <p className="muted small">{range}. {sortText}. Trend: one column per month, the latest highlighted.
            {hasWhatsApp && ' Counts are Messages and WhatsApp together; the WhatsApp column says how many were WhatsApp.'}
            {hasCalls && ' Calls: phone and FaceTime calls that connected, either way; they count as being in touch.'}</p>
          <Pager paged={pagedPeople} noun="people" />
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>{th('name', 'Name')}{th('tags', 'Tags')}{th('sent', 'Sent', true)}{th('received', 'Received', true)}
                  {hasWhatsApp && th('whatsapp', 'WhatsApp', true, 'How many of the messages were on WhatsApp (the rest: Messages)')}
                  {hasCalls && th('calls', 'Calls', true, 'Phone and FaceTime calls that connected, either way')}
                  {th('months', 'Months', true)}{th('trend', 'Trend', false, 'Sorts by this month\'s messages')}
                  {th('usually', 'Usually')}
                  {th('you_start', 'You start', true, 'Share of conversations you started (last year)')}
                  {th('last', 'Last in touch')}</tr>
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

      {view === 'people' && shape === 'graph' && <ComparePeople months={months} initial={compareIds} />}

      {view === 'tags' && tagData && tagData.tags.length > 0 && (
        <section className="card stack section-gap">
          <p className="muted small">{range}. Hover or tab to a tag for its numbers.</p>
          <TagBars tags={tagData.tags} />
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
