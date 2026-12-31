import { useEffect, useState } from 'react'
import { get } from '../api.ts'
import { zoneOption, zoneText } from '../sendTimes.ts'
import CitySearch from './CitySearch.tsx'

export interface ZoneOption { zone: string; label: string }

/** Every time zone the browser knows, for "Other…". */
const ALL_ZONES: string[] = (() => {
  try { return Intl.supportedValuesOf('timeZone') } catch { return [] }
})()

let commonZones: Promise<ZoneOption[]> | null = null
function loadCommon(): Promise<ZoneOption[]> {
  commonZones ??= get<ZoneOption[]>('/time-zones/common').catch(() => { commonZones = null; return [] })
  return commonZones
}

/** A time zone box: `zones` (a country's) if given, else the common ones from the server,
 *  then Other… to type any name; each with its UTC offset and the time there now. Below it,
 *  a city search: a city picked there is added to the box and chosen.
 *  `allowNone` adds "None: my daily run time" (value ""). */
export default function ZonePicker({ id, label, value, onChange, zones, allowNone }: {
  id: string; label: string; value: string; onChange: (zone: string) => void
  zones?: ZoneOption[]; allowNone?: boolean
}) {
  const [common, setCommon] = useState<ZoneOption[]>([])
  const [other, setOther] = useState(false)
  const [city, setCity] = useState<ZoneOption | null>(null)
  useEffect(() => { if (!zones) void loadCommon().then(setCommon) }, [zones])
  const base = zones ?? common
  const listed = city && !base.some((z) => z.zone === city.zone) ? [city, ...base] : base
  const known = value === '' || listed.some((z) => z.zone === value)

  return (
    <div className="field zone-field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={other || !known ? '__other' : value} onChange={(e) => {
        if (e.target.value === '__other') { setOther(true); onChange('') } else { setOther(false); onChange(e.target.value) }
      }}>
        {allowNone ? <option value="">None: my daily run time</option> : <option value="">Choose…</option>}
        {listed.map((z) => <option key={z.zone} value={z.zone}>{zoneOption(city?.zone === z.zone ? city.label : z.label, z.zone)}</option>)}
        <option value="__other">Other…</option>
      </select>
      {(other || !known) && (
        <>
          <input aria-label={`${label}: name`} value={value} onChange={(e) => onChange(e.target.value)}
            placeholder="Start typing a city, e.g. Europe/Lisbon" list={`${id}-names`} />
          <datalist id={`${id}-names`}>{ALL_ZONES.map((z) => <option key={z} value={z} label={zoneText(z)} />)}</datalist>
        </>
      )}
      <CitySearch id={`${id}-city`} label={label} onPick={(zone, name) => {
        setCity({ zone, label: name }); setOther(false); onChange(zone)
      }} />
    </div>
  )
}
