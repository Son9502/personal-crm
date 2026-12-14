import { useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { monthLabel } from '../dates.ts'
import type { CompareData, TagReport } from '../types.ts'

/* The Report's extra charts, built to the dataviz method: the form picked for the job (no
 * donuts: tags overlap, and bars on one baseline compare better), validated categorical
 * slots 1-3 (styles.css, light and dark), thin marks, one axis, a tooltip on hover and
 * keyboard focus, and a table view so nothing needs the colours or the hover. */

const pct = (n: number, of: number) => (of ? Math.round((n / of) * 100) : 0)
const fmt = (n: number) => n.toLocaleString()

function niceMax(v: number): number {
  if (v <= 4) return 4
  const step = 10 ** Math.floor(Math.log10(v))
  const m = v / step
  return (m <= 2 ? 2 : m <= 5 ? 5 : 10) * step
}

// ---------- Messages or WhatsApp: one whole, two parts -> a tall segmented bar ----------

/** How the period's messages split between Messages (iMessage and SMS) and WhatsApp. */
export function ChannelSplit({ total, whatsapp, calls, scope }: {
  total: number; whatsapp: number; calls: number; scope: string
}) {
  const [hover, setHover] = useState<number | null>(null)
  const [table, setTable] = useState(false)
  const parts = [
    { name: 'Messages (iMessage and SMS)', value: Math.max(0, total - whatsapp), slot: 1 },
    { name: 'WhatsApp', value: whatsapp, slot: 2 },
  ]
  if (total === 0) {
    return <figure className="chart"><figcaption className="chart-head"><span>Messages or WhatsApp</span></figcaption>
      <p className="muted small">No messages in this period{scope}.</p></figure>
  }
  const label = parts.map((p) => `${p.name} ${fmt(p.value)} (${pct(p.value, total)}%)`).join(', ')
  return (
    <figure className="chart">
      <figcaption className="chart-head">
        <span>Messages or WhatsApp</span>
        <button type="button" className="link small" onClick={() => setTable(!table)}>{table ? 'As a chart' : 'As a table'}</button>
      </figcaption>
      {table ? (
        <table className="chart-table small">
          <thead><tr><th>Where</th><th className="num">Messages</th><th className="num">Share</th></tr></thead>
          <tbody>{parts.map((p) => <tr key={p.name}><td>{p.name}</td><td className="num">{fmt(p.value)}</td>
            <td className="num">{pct(p.value, total)}%</td></tr>)}</tbody>
        </table>
      ) : (
        <>
          <div className="seg-bar" role="img" aria-label={`Of ${fmt(total)} messages${scope}: ${label}`}>
            {parts.map((p, i) => {
              if (p.value === 0) return null
              const width = (p.value / total) * 100
              return (
                <div key={p.name} className={`seg-part s${p.slot}${hover === i ? ' on' : ''}`} style={{ width: `${width}%` }}
                  tabIndex={0} aria-label={`${p.name}: ${fmt(p.value)}, ${pct(p.value, total)}%`}
                  onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}
                  onFocus={() => setHover(i)} onBlur={() => setHover(null)}>
                  {width >= 9 && <span>{pct(p.value, total)}%</span>}
                  {hover === i && (
                    <div className="chart-tip" style={{ left: '50%', top: 'calc(100% + 6px)' }}>
                      <strong>{fmt(p.value)}</strong><span className="muted">{p.name} · {pct(p.value, total)}%</span>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
          <ul className="legend plain">
            {parts.map((p) => <li key={p.name}><i className={`swatch s${p.slot}`} />{p.name}</li>)}
          </ul>
        </>
      )}
      <p className="muted small">{fmt(total)} messages{scope}{calls > 0 ? `, and ${fmt(calls)} call(s) (not in the bar)` : ''}.</p>
    </figure>
  )
}

// ---------- Messages by tag: parts that overlap -> ranked horizontal bars, one hue ----------

/** Each tag's messages in the period, most first. A person with two tags counts in both. */
export function TagBars({ tags }: { tags: TagReport['tags'] }) {
  const [hover, setHover] = useState<number | null>(null)
  const [table, setTable] = useState(false)
  const rows = [...tags].map((t) => ({ ...t, total: t.sent + t.received })).sort((a, b) => b.total - a.total
    || a.name.localeCompare(b.name))
  if (rows.length === 0) return null
  const max = Math.max(1, ...rows.map((r) => r.total))
  const ROW = 30
  const BAR = 16
  const NAME_W = 150
  const W = 720
  const VALUE_W = 64
  const plotW = W - NAME_W - VALUE_W
  const H = rows.length * ROW
  return (
    <figure className="chart">
      <figcaption className="chart-head">
        <span>Messages by tag</span>
        <button type="button" className="link small" onClick={() => setTable(!table)}>{table ? 'As a chart' : 'As a table'}</button>
      </figcaption>
      {table ? (
        <table className="chart-table small">
          <thead><tr><th>Tag</th><th className="num">Messages</th><th className="num">Sent</th><th className="num">Received</th>
            <th className="num">In touch</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.name}><td>{r.name}</td><td className="num">{fmt(r.total)}</td>
            <td className="num">{fmt(r.sent)}</td><td className="num">{fmt(r.received)}</td>
            <td className="num">{r.in_touch} of {r.members}</td></tr>)}</tbody>
        </table>
      ) : (
        <div className="chart-box">
          <svg viewBox={`0 0 ${W} ${H}`} role="img"
            aria-label={`Messages by tag: ${rows.map((r) => `${r.name} ${fmt(r.total)}`).join('; ')}`}>
            {rows.map((r, i) => {
              const y = i * ROW + (ROW - BAR) / 2
              const w = (r.total / max) * plotW
              return (
                <g key={r.name} tabIndex={0} className="bar-row" onPointerEnter={() => setHover(i)}
                  onPointerLeave={() => setHover(null)} onFocus={() => setHover(i)} onBlur={() => setHover(null)}
                  aria-label={`${r.name}: ${fmt(r.total)} messages, ${r.in_touch} of ${r.members} in touch`}>
                  <rect x={0} y={i * ROW} width={W} height={ROW} className={hover === i ? 'hit on' : 'hit'} />
                  <text x={NAME_W - 10} y={i * ROW + ROW / 2} className="axis name" textAnchor="end" dominantBaseline="middle">
                    {r.name.length > 22 ? `${r.name.slice(0, 21)}…` : r.name}</text>
                  {w > 0 && <path d={roundedRight(NAME_W, y, w, BAR)} className="s1" />}
                  <text x={NAME_W + w + 6} y={i * ROW + ROW / 2} className="value" dominantBaseline="middle">{fmt(r.total)}</text>
                </g>
              )
            })}
            <line x1={NAME_W} x2={NAME_W} y1={0} y2={H} className="baseline" />
          </svg>
          {hover !== null && (
            <div className="chart-tip" style={{ left: '50%', top: `${((hover * ROW + ROW) / H) * 100}%` }}>
              <strong>{fmt(rows[hover].total)} messages</strong>
              <span className="muted">{rows[hover].name} · {fmt(rows[hover].sent)} sent, {fmt(rows[hover].received)} received</span>
              <span className="muted">{rows[hover].in_touch} of {rows[hover].members} in touch</span>
            </div>
          )}
        </div>
      )}
      <p className="muted small">Someone with two tags counts in both, so these don’t add up to your total.</p>
    </figure>
  )
}

/** A horizontal bar: square at the baseline (left), 4px rounded at its end. */
function roundedRight(x: number, y: number, w: number, h: number): string {
  const r = Math.min(4, w, h / 2)
  return `M${x},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h - r} Q${x + w},${y + h} ${x + w - r},${y + h} H${x} Z`
}

// ---------- Compare people: change over time, 2-3 series -> lines ----------

export type CompareMeasure = 'total' | 'calls'

/** Two or three people month by month: one line each in the colour of their slot (it
 *  follows the person, never their rank), a crosshair with every value, and a table. */
export function CompareChart({ data, slots, measure }: {
  data: CompareData; slots: Map<number, number>; measure: CompareMeasure
}) {
  const [at, setAt] = useState<number | null>(null)
  const [table, setTable] = useState(false)
  const svg = useRef<SVGSVGElement | null>(null)
  const W = 720
  const H = 260
  const PAD = { top: 14, right: 16, bottom: 28, left: 44 }
  const n = data.months.length
  const innerW = W - PAD.left - PAD.right
  const innerH = H - PAD.top - PAD.bottom
  const max = niceMax(Math.max(1, ...data.people.flatMap((p) => p.monthly.map((m) => m[measure]))))
  const x = (i: number) => PAD.left + (n === 1 ? innerW / 2 : (i / (n - 1)) * innerW)
  const y = (v: number) => PAD.top + innerH - (v / max) * innerH
  const unit = measure === 'calls' ? 'calls' : 'messages'
  const every = Math.ceil(n / 12)                 // month labels that fit

  function pick(e: PointerEvent<SVGSVGElement>) {
    const rect = svg.current?.getBoundingClientRect()
    if (!rect) return
    const px = ((e.clientX - rect.left) / rect.width) * W
    setAt(Math.max(0, Math.min(n - 1, Math.round(((px - PAD.left) / innerW) * (n - 1)))))
  }
  function onKey(e: KeyboardEvent<SVGSVGElement>) {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault()
      setAt((v) => Math.max(0, Math.min(n - 1, (v ?? n - 1) + (e.key === 'ArrowLeft' ? -1 : 1))))
    } else if (e.key === 'Escape') setAt(null)
  }

  return (
    <figure className="chart">
      <figcaption className="chart-head">
        <span>{measure === 'calls' ? 'Calls each month' : 'Messages each month'}</span>
        <span className="legend">
          {data.people.map((p) => <span key={p.id}><i className={`line-key s${slots.get(p.id) ?? 1}`} />{p.name}</span>)}
          <button type="button" className="link small" onClick={() => setTable(!table)}>{table ? 'As a chart' : 'As a table'}</button>
        </span>
      </figcaption>
      {table ? (
        <div className="table-scroll">
          <table className="chart-table small">
            <thead><tr><th>Month</th>{data.people.map((p) => <th key={p.id} className="num">{p.name}</th>)}</tr></thead>
            <tbody>{data.months.map((m, i) => <tr key={m}><td>{monthLabel(m, true)}</td>
              {data.people.map((p) => <td key={p.id} className="num">{fmt(p.monthly[i][measure])}</td>)}</tr>)}</tbody>
            <tfoot><tr><th>Total</th>{data.people.map((p) => <th key={p.id} className="num">
              {fmt(p.monthly.reduce((s, m) => s + m[measure], 0))}</th>)}</tr></tfoot>
          </table>
        </div>
      ) : (
        <div className="chart-box">
          <svg ref={svg} viewBox={`0 0 ${W} ${H}`} role="img" tabIndex={0} className="compare-svg"
            aria-label={`${unit} each month for ${data.people.map((p) => `${p.name}: ${p.monthly.map((m) => m[measure]).join(', ')}`).join('; ')}. Left and right arrow keys move through the months.`}
            onPointerMove={pick} onPointerLeave={() => setAt(null)} onKeyDown={onKey} onBlur={() => setAt(null)}>
            {[0, max / 2, max].map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className="grid" />
                <text x={PAD.left - 8} y={y(t)} className="axis" textAnchor="end" dominantBaseline="middle">{fmt(t)}</text>
              </g>
            ))}
            {data.months.map((m, i) => (i % every === 0 || i === n - 1) && (
              <text key={m} x={x(i)} y={H - 8} className="axis" textAnchor="middle">{monthLabel(m)}</text>
            ))}
            {at !== null && <line x1={x(at)} x2={x(at)} y1={PAD.top} y2={PAD.top + innerH} className="crosshair" />}
            {data.people.map((p) => {
              const slot = slots.get(p.id) ?? 1
              const pts = p.monthly.map((m, i) => `${x(i)},${y(m[measure])}`).join(' ')
              return (
                <g key={p.id}>
                  <polyline points={pts} className={`series-line s${slot}`} />
                  {n === 1 && <circle cx={x(0)} cy={y(p.monthly[0][measure])} r={4} className={`series-dot s${slot}`} />}
                  {at !== null && <circle cx={x(at)} cy={y(p.monthly[at][measure])} r={4.5} className={`series-dot s${slot}`} />}
                </g>
              )
            })}
          </svg>
          {at !== null && (
            <div className="chart-tip" style={{ left: `${(x(at) / W) * 100}%` }}>
              <span className="muted">{monthLabel(data.months[at], true)}</span>
              {[...data.people].sort((a, b) => b.monthly[at][measure] - a.monthly[at][measure]).map((p) => (
                <span key={p.id} className="tip-line"><i className={`line-key s${slots.get(p.id) ?? 1}`} />
                  <strong>{fmt(p.monthly[at][measure])}</strong> <span className="muted">{p.name}</span></span>
              ))}
            </div>
          )}
        </div>
      )}
    </figure>
  )
}
