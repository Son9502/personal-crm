/** A small single-series column chart (one colour, no legend: the heading names it).
 *  Each column has a tooltip and the whole chart an accessible description; the same
 *  numbers are in the section's table view. */
export default function MiniColumns({ values, labels, every = 1, label }: {
  values: number[]; labels: string[]; every?: number; label: string
}) {
  const h = 70, gap = 2
  const n = values.length
  const width = 100 / n
  const max = Math.max(1, ...values)
  const bar = n <= 7 ? 5 : 10 - gap      // few columns: keep each bar slim (spec: <= 24px)
  const pad = (10 - bar) / 2
  return (
    <div className="mini-cols viz-root">
      <svg viewBox={`0 0 ${n * 10} ${h}`} preserveAspectRatio="none" role="img"
        aria-label={`${label}: ${labels.map((l, i) => `${l} ${values[i]}`).join(', ')}`}>
        {values.map((v, i) => {
          const bh = v ? Math.max(2, (v / max) * (h - 2)) : 0
          return (
            <g key={labels[i]}>
              <rect x={i * 10 + gap / 2} y={0} width={10 - gap} height={h} fill="transparent">
                <title>{`${labels[i]}: ${v}`}</title>
              </rect>
              {v > 0 && <rect className="s1" x={i * 10 + pad} y={h - bh} width={bar} height={bh} rx={1.5}>
                <title>{`${labels[i]}: ${v}`}</title>
              </rect>}
            </g>
          )
        })}
      </svg>
      <div className="mini-labels">
        {labels.map((l, i) => (
          <span key={l} style={{ width: `${width}%` }}>{i % every === 0 ? l : ''}</span>
        ))}
      </div>
    </div>
  )
}
