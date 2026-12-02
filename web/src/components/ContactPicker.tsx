import { useId, useState } from 'react'
import type { Contact } from '../types.ts'

const MAX_SHOWN = 20

/** Pick people by searching: nobody is listed until you type part of a name, nickname,
 *  number or email, so a long contact list doesn't fill the page. Picked people stay
 *  above the search as chips. */
export default function ContactPicker({ contacts, picked, onChange, label }: {
  contacts: Contact[]; picked: number[]; onChange: (ids: number[]) => void; label: string
}) {
  const [q, setQ] = useState('')
  const id = useId()
  const needle = q.trim().toLowerCase()
  const digits = needle.replace(/\D/g, '')
  const matches = needle ? contacts.filter((c) =>
    c.name.toLowerCase().includes(needle) || (c.nickname ?? '').toLowerCase().includes(needle)
    || [c.handle, ...(c.other_handles ?? [])].some((h) => h.toLowerCase().includes(needle)
      || (digits.length >= 3 && h.replace(/\D/g, '').includes(digits)))) : []
  const shown = matches.slice(0, MAX_SHOWN)
  const chosen = contacts.filter((c) => picked.includes(c.id))
  const toggle = (cid: number, on: boolean) =>
    onChange(on ? [...picked, cid] : picked.filter((i) => i !== cid))

  return (
    <fieldset className="plain-fieldset stack">
      <legend className="muted small">{label}</legend>
      {chosen.length > 0 && (
        <ul className="plain chips" aria-label="Picked">
          {chosen.map((c) => (
            <li key={c.id} className="chip">
              {c.name}
              <button type="button" className="link" aria-label={`Unpick ${c.name}`}
                onClick={() => toggle(c.id, false)}>×</button>
            </li>
          ))}
        </ul>
      )}
      <label htmlFor={id} className="visually-hidden">Search people</label>
      <input id={id} type="search" placeholder="Search by name, nickname or number" value={q}
        autoComplete="off" onChange={(e) => setQ(e.target.value)} />
      {!needle && (
        <span className="muted small">
          {contacts.length ? `Type to find people (${contacts.length} to choose from).` : 'Nobody to add.'}
        </span>
      )}
      {needle && (
        <div className="picker" role="group" aria-label="Matches">
          {shown.length === 0 && <span className="muted small">Nobody matches “{q.trim()}”.</span>}
          {shown.map((c) => (
            <label key={c.id} className="check">
              <input type="checkbox" checked={picked.includes(c.id)}
                onChange={(e) => toggle(c.id, e.target.checked)} />
              {c.name}{c.nickname && <span className="muted"> ({c.nickname})</span>}
            </label>
          ))}
          {matches.length > MAX_SHOWN && (
            <span className="muted small">…and {matches.length - MAX_SHOWN} more: keep typing to narrow it down.</span>
          )}
        </div>
      )}
    </fieldset>
  )
}
