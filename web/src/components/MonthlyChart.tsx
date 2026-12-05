import { useState } from 'react'
import { monthLabel } from '../dates.ts'

export interface MonthPoint { month: string; sent: number; received: number; calls: number }

const W = 720
const H = 240
const PAD = { top: 16, right: 12, bottom: 28, left: 44 }

function niceMax(v: number): number {
  if (v <= 4) return 4
  const step = 10 ** Math.floor(Math.log10(v))
  return Math.ceil(v / step) * step
}

/** Messages sent and received, month by month: grouped bars (sent, then received), one
 *  y-axis, a legend, and a tooltip per month. Colors are the validated categorical slots
 *  1 and 2 (--series-1 / --series-2 in styles.css, stepped for dark mode). */
export function MessagesChart({ data }: { data: MonthPoint[] }) {
  const [hover, setHover] = useState<number | null>(null)
  const max = niceMax(Math.max(1, ...data.map((d) => Math.max(d.sent, d.received))))
  const innerW = W - PAD.left - PAD.right
  const innerH = H - PAD.top - PAD.bottom
  const slot = innerW / data.length
  const bar = Math.min(22, (slot - 10) / 2)
  const y = (v: number) => PAD.top + innerH - (v / max) * innerH
  const ticks = [0, max / 2, max]
  const last = data.length - 1

  return (
    <figure className="chart">
      <figcaption className="chart-head">
        <span>Messages each month</span>
        <span className="legend">
          <span><i className="swatch s1" />Sent</span>
          <span><i className="swatch s2" />Received</span>
        </span>
      </figcaption>
      <div className="chart-box">
        <svg viewBox={`0 0 ${W} ${H}`} role="img"
          aria-label={`Messages sent and received each month: ${data.map((d) => `${monthLabel(d.month)} ${d.sent} sent, ${d.received} received`).join('; ')}`}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className="grid" />
              <text x={PAD.left - 8} y={y(t)} className="axis" textAnchor="end" dominantBaseline="middle">{t}</text>
            </g>
          ))}
          {data.map((d, i) => {
            const x0 = PAD.left + i * slot + (slot - (2 * bar + 2)) / 2
            return (
              <g key={d.month} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
                <rect x={PAD.left + i * slot} y={PAD.top} width={slot} height={innerH} className={hover === i ? 'hit on' : 'hit'} />
                <path d={roundedTop(x0, y(d.sent), bar, y(0) - y(d.sent))} className="s1" />
                <path d={roundedTop(x0 + bar + 2, y(d.received), bar, y(0) - y(d.received))} className="s2" />
                {i === last && (
                  <>
                    <text x={x0 + bar / 2} y={y(d.sent) - 5} className="value" textAnchor="middle">{d.sent}</text>
                    <text x={x0 + bar * 1.5 + 2} y={y(d.received) - 5} className="value" textAnchor="middle">{d.received}</text>
                  </>
                )}
                <text x={PAD.left + i * slot + slot / 2} y={H - 8} className="axis" textAnchor="middle">
                  {monthLabel(d.month)}</text>
              </g>
            )
          })}
          <line x1={PAD.left} x2={W - PAD.right} y1={y(0)} y2={y(0)} className="baseline" />
        </svg>
        {hover !== null && (
          <div className="chart-tip" style={{ left: `${((PAD.left + (hover + 0.5) * slot) / W) * 100}%` }}>
            <strong>{monthLabel(data[hover].month, true)}</strong>
            <span><i className="swatch s1" />{data[hover].sent} sent</span>
            <span><i className="swatch s2" />{data[hover].received} received</span>
            {data[hover].calls > 0 && <span className="muted">{data[hover].calls} call(s)</span>}
          </div>
        )}
      </div>
    </figure>
  )
}

/** Calls each month (one series, its own chart: never a second y-axis on the one above). */
export function CallsChart({ data }: { data: MonthPoint[] }) {
  const [hover, setHover] = useState<number | null>(null)
  const h = 150
  const max = niceMax(Math.max(1, ...data.map((d) => d.calls)))
  const innerW = W - PAD.left - PAD.right
  const innerH = h - PAD.top - PAD.bottom
  const slot = innerW / data.length
  const bar = Math.min(22, slot - 10)
  const y = (v: number) => PAD.top + innerH - (v / max) * innerH
  return (
    <figure className="chart">
      <figcaption className="chart-head"><span>Calls each month</span></figcaption>
      <div className="chart-box">
        <svg viewBox={`0 0 ${W} ${h}`} role="img"
          aria-label={`Calls each month: ${data.map((d) => `${monthLabel(d.month)} ${d.calls}`).join('; ')}`}>
          {[0, max].map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className="grid" />
              <text x={PAD.left - 8} y={y(t)} className="axis" textAnchor="end" dominantBaseline="middle">{t}</text>
            </g>
          ))}
          {data.map((d, i) => (
            <g key={d.month} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <rect x={PAD.left + i * slot} y={PAD.top} width={slot} height={innerH} className={hover === i ? 'hit on' : 'hit'} />
              <path d={roundedTop(PAD.left + i * slot + (slot - bar) / 2, y(d.calls), bar, y(0) - y(d.calls))} className="s1" />
              <text x={PAD.left + i * slot + slot / 2} y={h - 8} className="axis" textAnchor="middle">{monthLabel(d.month)}</text>
            </g>
          ))}
          <line x1={PAD.left} x2={W - PAD.right} y1={y(0)} y2={y(0)} className="baseline" />
        </svg>
        {hover !== null && (
          <div className="chart-tip" style={{ left: `${((PAD.left + (hover + 0.5) * slot) / W) * 100}%` }}>
            <strong>{monthLabel(data[hover].month, true)}</strong><span>{data[hover].calls} call(s)</span>
          </div>
        )}
      </div>
    </figure>
  )
}

/** A bar with a 4px rounded top, anchored square to the baseline. */
function roundedTop(x: number, top: number, w: number, h: number): string {
  if (h <= 0) return ''
  const r = Math.min(4, w / 2, h)
  return `M${x},${top + h} V${top + r} Q${x},${top} ${x + r},${top} H${x + w - r} Q${x + w},${top} ${x + w},${top + r} V${top + h} Z`
}
