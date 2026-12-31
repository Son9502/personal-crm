import { useEffect, useState } from 'react'
import { get } from '../api.ts'
import { zoneText } from '../sendTimes.ts'

export interface City { city: string; region: string; country: string; zone: string; label: string }

/** "Or type a city": cities from the list built into Carmen (looked up on this Mac, never
 *  online), each with its time zone and the time there now. Picking one calls onPick with
 *  its zone and a label ("Portland, Oregon, US"). */
export default function CitySearch({ id, label, onPick }: {
  id: string; label: string; onPick: (zone: string, label: string) => void
}) {
  const [query, setQuery] = useState('')
  const [result, setResult] = useState<{ q: string; rows: City[] } | null>(null)
  const q = query.trim()
  const found = q.length >= 2 && result?.q === q ? result.rows : null   // only what was typed now

  useEffect(() => {
    if (q.length < 2) return
    let live = true
    const wait = setTimeout(() => {
      get<City[]>(`/time-zones/cities?q=${encodeURIComponent(q)}`)
        .then((rows) => { if (live) setResult({ q, rows }) })
        .catch(() => { if (live) setResult({ q, rows: [] }) })
    }, 150)
    return () => { live = false; clearTimeout(wait) }
  }, [q])

  return (
    <div className="city-search">
      <input id={id} type="search" aria-label={`${label}: city`} value={query} autoComplete="off"
        onChange={(e) => setQuery(e.target.value)} placeholder="Or type a city: Lagos, Portland, Maine…" />
      {found && found.length > 0 && (
        <ul className="city-results" aria-label="Matching cities">
          {found.map((c) => (
            <li key={`${c.label}|${c.zone}`}>
              <button type="button" onClick={() => { onPick(c.zone, c.label); setQuery('') }}>
                <span>{c.label}</span> <span className="muted small">{zoneText(c.zone)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {found && found.length === 0 && (
        <p className="muted small" role="status">No city by that name: try a bigger one nearby, or Other… for every zone name.</p>
      )}
    </div>
  )
}
