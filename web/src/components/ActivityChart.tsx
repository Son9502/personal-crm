import { useEffect, useRef, useState } from 'react'
import { monthLabel } from '../dates.ts'
import type { ActivityMonth } from '../types.ts'

/** Messages sent and received per month: stacked columns (received at the base, sent
 *  on top), a legend, the busiest month labelled, a tooltip on hover and keyboard focus,
 *  and a table view. Colors are --series-1 / --series-2 (validated for both themes). */

const HEIGHT = 180
const PAD = { top: 18, right: 8, bottom: 22, left: 30 }
const GAP = 2       // surface gap between stacked segments
const RADIUS = 4    // rounded data end, square at the baseline

function niceMax(v: number): number {
  if (v <= 4) return 4
  const step = 10 ** Math.floor(Math.log10(v))
  for (const m of [1, 2, 2.5, 5, 10]) if (m * step >= v) return m * step
  return 10 * step
}

/** A column segment with only its top corners rounded. */
function topRounded(x: number, y: number, w: number, h: number, r: number): string {
  const rr = Math.min(r, h, w / 2)
  return `M${x},${y + h} V${y + rr} Q${x},${y} ${x + rr},${y} H${x + w - rr} ` +
    `Q${x + w},${y} ${x + w},${y + rr} V${y + h} Z`
}

export default function ActivityChart({ months, name }: { months: ActivityMonth[]; name: string }) {
  const wrap = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(640)
  const [active, setActive] = useState<number | null>(null)
  const [asTable, setAsTable] = useState(false)

  useEffect(() => {
    const el = wrap.current
    if (!el) return
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(280, entry.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [asTable])  // the chart's element is new each time it comes back from the table view

  const totals = months.map((m) => m.sent + m.received)
  const peak = Math.max(0, ...totals)
  const max = niceMax(peak)
  const plotW = width - PAD.left - PAD.right
  const plotH = HEIGHT - PAD.top - PAD.bottom
  const band = plotW / months.length
  const barW = Math.min(24, band * 0.6)
  const y = (v: number) => PAD.top + plotH - (v / max) * plotH
  const ticks = [0, max / 2, max]
  const peakIndex = peak ? totals.indexOf(peak) : -1
  const everyOther = band < 34
  const sum = (k: 'sent' | 'received' | 'whatsapp') => months.reduce((a, m) => a + (m[k] ?? 0), 0)
  const anyWhatsApp = sum('whatsapp') > 0
  /** Beside the hovered column (right of it, or left near the edge), never over it. */
  const tipPosition = (i: number) => {
    const center = PAD.left + band * i + band / 2
    const right = center + barW / 2 + 10
    return right + 150 <= width ? { left: right } : { left: Math.max(0, center - barW / 2 - 160) }
  }

  return (
    <div className="viz-root stack">
      <div className="viz-head">
        <ul className="legend" aria-label="Legend">
          <li><span className="swatch s2" />Received</li>
          <li><span className="swatch s1" />Sent</li>
        </ul>
        <button className="link small" onClick={() => setAsTable((v) => !v)}>
          {asTable ? 'Show chart' : 'Show as table'}
        </button>
      </div>

      {asTable ? (
        <table className="data-table small">
          <thead><tr><th>Month</th><th>Sent</th><th>Received</th>{anyWhatsApp && <th>Of them, WhatsApp</th>}</tr></thead>
          <tbody>
            {months.map((m) => (
              <tr key={m.month}><td>{monthLabel(m.month, true)}</td><td>{m.sent}</td><td>{m.received}</td>
                {anyWhatsApp && <td>{m.whatsapp}</td>}</tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div ref={wrap} className="chart-wrap" onPointerLeave={() => setActive(null)}>
          <svg width={width} height={HEIGHT} role="img"
            aria-label={`${name}: messages per month, last ${months.length} months. ` +
              `${sum('sent')} sent, ${sum('received')} received` +
              (anyWhatsApp ? `, ${sum('whatsapp')} of them on WhatsApp.` : '.')}>
            {ticks.map((t) => (
              <g key={t}>
                <line className="grid" x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} />
                <text className="axis" x={PAD.left - 6} y={y(t)} dy="0.32em" textAnchor="end">
                  {Number.isInteger(t) ? t.toLocaleString() : t.toFixed(1)}
                </text>
              </g>
            ))}
            {months.map((m, i) => {
              const x = PAD.left + band * i + (band - barW) / 2
              const recH = (m.received / max) * plotH
              const sentH = (m.sent / max) * plotH
              const gap = m.received && m.sent ? GAP : 0
              const base = PAD.top + plotH
              return (
                <g key={m.month} className={active === i ? 'col active' : 'col'}
                  tabIndex={0} role="img"
                  aria-label={`${monthLabel(m.month, true)}: ${m.sent} sent, ${m.received} received`}
                  onPointerEnter={() => setActive(i)} onFocus={() => setActive(i)}
                  onBlur={() => setActive(null)}>
                  {/* hit target: the whole band, bigger than the marks */}
                  <rect x={PAD.left + band * i} y={PAD.top} width={band} height={plotH} fill="transparent" />
                  {m.received > 0 && (
                    m.sent > 0
                      ? <rect className="s2" x={x} y={base - recH} width={barW} height={recH} />
                      : <path className="s2" d={topRounded(x, base - recH, barW, recH, RADIUS)} />
                  )}
                  {m.sent > 0 && (
                    <path className="s1"
                      d={topRounded(x, base - recH - gap - sentH, barW, Math.max(sentH, 0.5), RADIUS)} />
                  )}
                  {i === peakIndex && (
                    <text className="value" x={x + barW / 2} y={y(peak) - 5} textAnchor="middle">{peak}</text>
                  )}
                  {(!everyOther || (months.length - 1 - i) % 2 === 0) && (
                    <text className="axis" x={x + barW / 2} y={HEIGHT - 6} textAnchor="middle">
                      {monthLabel(m.month)}
                    </text>
                  )}
                </g>
              )
            })}
          </svg>
          {active !== null && (
            <div className="tooltip" role="status" style={tipPosition(active)}>
              <div className="tip-title">{monthLabel(months[active].month, true)}</div>
              <div className="tip-row"><span className="key k1" /><strong>{months[active].sent}</strong> sent</div>
              <div className="tip-row"><span className="key k2" /><strong>{months[active].received}</strong> received</div>
              {months[active].whatsapp > 0 && (
                <div className="tip-row muted">{months[active].whatsapp} of them on WhatsApp</div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
