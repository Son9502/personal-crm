import { useState } from 'react'
import type { Contact } from '../types.ts'

/** Tick people from a searchable list. */
export default function ContactPicker({ contacts, picked, onChange, label }: {
  contacts: Contact[]; picked: number[]; onChange: (ids: number[]) => void; label: string
}) {
  const [q, setQ] = useState('')
  const shown = contacts.filter((c) => !q || c.name.toLowerCase().includes(q.toLowerCase()))
  return (
    <fieldset className="plain-fieldset stack">
      <legend className="muted small">{label}</legend>
      <input type="search" aria-label="Filter people" placeholder="Filter by name" value={q}
        onChange={(e) => setQ(e.target.value)} />
      <div className="picker">
        {shown.length === 0 && <span className="muted small">Nobody to add.</span>}
        {shown.map((c) => (
          <label key={c.id} className="check">
            <input type="checkbox" checked={picked.includes(c.id)}
              onChange={(e) => onChange(e.target.checked ? [...picked, c.id] : picked.filter((i) => i !== c.id))} />
            {c.name}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
