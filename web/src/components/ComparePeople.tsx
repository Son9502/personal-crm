import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get } from '../api.ts'
import { personOptions } from '../connectionsShared.ts'
import type { CompareData, Contact } from '../types.ts'
import Avatar from './Avatar.tsx'
import { CompareChart, type CompareMeasure } from './ExtraCharts.tsx'
import PersonSelect from './PersonSelect.tsx'

const SLOTS = 3

/** Pick up to three people and see them side by side, month by month ("am I drifting from
 *  Sam?"). Each slot keeps its colour: removing the first doesn't repaint the others. */
export default function ComparePeople({ months, initial }: { months: number; initial: number[] }) {
  const [contacts, setContacts] = useState<Contact[]>([])
  const [slots, setSlots] = useState<(number | null)[]>(() =>
    Array.from({ length: SLOTS }, (_, i) => initial[i] ?? null))
  const [measure, setMeasure] = useState<CompareMeasure>('total')
  const [data, setData] = useState<CompareData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { get<Contact[]>('/contacts').then(setContacts).catch(() => {}) }, [])
  const ids = slots.filter((x): x is number => x !== null)
  const key = ids.join(',')

  useEffect(() => {
    if (!key) return
    let live = true
    get<CompareData>(`/report/compare?ids=${key}&months=${months}`)
      .then((d) => { if (live) { setData(d); setError(null) } })
      .catch((err) => { if (live) setError(err instanceof ApiError ? err.message : 'Could not load') })
    return () => { live = false }
  }, [key, months])

  const colour = useMemo(() => new Map(slots.flatMap((id, i) => (id === null ? [] : [[id, i + 1] as [number, number]]))), [slots])
  const options = (i: number) => personOptions(contacts, { without: slots.filter((x, j) => x !== null && j !== i) as number[] })
  const shown = data && key && data.people.map((p) => p.id).join(',') === key ? data : null
  const hasCalls = shown ? shown.people.some((p) => p.calls > 0) : false

  return (
    <section className="card stack section-gap">
      <div className="section-head">
        <h2>Compare people</h2>
        {shown && hasCalls && (
          <div className="seg" role="group" aria-label="Compare">
            <button type="button" className={measure === 'total' ? 'on' : ''} aria-pressed={measure === 'total'}
              onClick={() => setMeasure('total')}>Messages</button>
            <button type="button" className={measure === 'calls' ? 'on' : ''} aria-pressed={measure === 'calls'}
              onClick={() => setMeasure('calls')}>Calls</button>
          </div>
        )}
      </div>
      <p className="muted small">Up to three people, month by month over the period above: are you drifting from
        someone? Messages and WhatsApp together.</p>
      <div className="filters compare-pick">
        {slots.map((id, i) => (
          <div key={i} className="compare-slot">
            <i className={`line-key s${i + 1}`} aria-hidden="true" />
            <PersonSelect label={`Person ${i + 1}`} value={id} options={options(i)}
              onChange={(v) => setSlots(slots.map((x, j) => (j === i ? v : x)))} />
            {id !== null && <button type="button" className="link small" aria-label={`Clear person ${i + 1}`}
              onClick={() => setSlots(slots.map((x, j) => (j === i ? null : x)))}>×</button>}
          </div>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      {!key && <p className="muted">Pick someone to start.</p>}
      {shown && (
        <>
          <CompareChart data={shown} slots={colour} measure={hasCalls ? measure : 'total'} />
          <ul className="plain compare-totals small">
            {shown.people.map((p) => (
              <li key={p.id} className="with-face">
                <Avatar id={p.id} name={p.name} photoId={p.photo_id} kind={p.kind} size={24} />
                <span><Link to={`/contacts/${p.id}`}>{p.name}</Link>: {p.total.toLocaleString()} messages
                  {p.calls > 0 && `, ${p.calls} call(s)`}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
