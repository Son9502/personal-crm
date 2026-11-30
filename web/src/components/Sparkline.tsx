import { monthLabel } from '../dates.ts'

/** One small column per month, oldest first: quiet months in the de-emphasis gray, the
 *  current month in the accent. Each column's value is in its tooltip and the label. */
export default function Sparkline({ values, months }: { values: number[]; months: string[] }) {
  const h = 22, w = 6, gap = 2
  const max = Math.max(1, ...values)
  const label = months.map((m, i) => `${monthLabel(m)} ${values[i]}`).join(', ')
  return (
    <svg className="spark" width={values.length * (w + gap)} height={h} role="img" aria-label={label}>
      {values.map((v, i) => {
        const bh = v ? Math.max(2, (v / max) * h) : 1
        return (
          <rect key={months[i]} x={i * (w + gap)} y={h - bh} width={w} height={bh} rx={v ? 1.5 : 0}
            className={!v ? 'none' : i === values.length - 1 ? 'now' : 'past'}>
            <title>{`${monthLabel(months[i], true)}: ${v}`}</title>
          </rect>
        )
      })}
    </svg>
  )
}
