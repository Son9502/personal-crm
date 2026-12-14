import { useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'

export interface PersonOption { id: number; name: string; sub?: string | null }

/** Pick one person from a dropdown: click (or focus) to open the whole list, type to
 *  narrow it, arrow keys and Enter to choose, Escape to close. */
export default function PersonSelect({ options, value, onChange, label, placeholder = 'Choose someone' }: {
  options: PersonOption[]; value: number | null; onChange: (id: number | null) => void; label: string
  placeholder?: string
}) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [hi, setHi] = useState(0)
  const list = useRef<HTMLUListElement | null>(null)
  const chosen = options.find((o) => o.id === value) ?? null
  const needle = q.trim().toLowerCase()
  const shown = useMemo(() => needle
    ? options.filter((o) => o.name.toLowerCase().includes(needle) || (o.sub ?? '').toLowerCase().includes(needle))
    : options, [options, needle])

  function pick(o: PersonOption) {
    onChange(o.id); setQ(''); setOpen(false)
  }

  function scrollTo(i: number) {
    list.current?.children[i]?.scrollIntoView({ block: 'nearest' })
  }

  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (!open) { setOpen(true); return }
      const next = Math.max(0, Math.min(shown.length - 1, hi + (e.key === 'ArrowDown' ? 1 : -1)))
      setHi(next); scrollTo(next)
    } else if (e.key === 'Enter' && open) {
      e.preventDefault()
      if (shown[hi]) pick(shown[hi])
    } else if (e.key === 'Escape') {
      setOpen(false); setQ('')
    }
  }

  return (
    <div className="field person-select">
      <label htmlFor={id}>{label}</label>
      <div className="person-select-box">
        <input id={id} role="combobox" aria-expanded={open} aria-controls={`${id}-list`} autoComplete="off"
          value={open ? q : chosen?.name ?? ''} placeholder={chosen ? chosen.name : placeholder}
          onFocus={() => { setOpen(true); setHi(0) }} onClick={() => setOpen(true)}
          onBlur={() => { setOpen(false); setQ('') }}
          onChange={(e) => { setQ(e.target.value); setHi(0); setOpen(true) }} onKeyDown={onKey} />
        <span className="person-select-caret" aria-hidden="true">▾</span>
        {open && (
          <ul id={`${id}-list`} ref={list} role="listbox" className="person-select-list">
            {shown.length === 0 && <li className="muted small">Nobody matches “{q.trim()}”.</li>}
            {shown.map((o, i) => (
              <li key={o.id} role="option" aria-selected={o.id === value}
                className={`${i === hi ? 'hi' : ''}${o.id === value ? ' on' : ''}`}
                onMouseDown={(e) => { e.preventDefault(); pick(o) }} onMouseEnter={() => setHi(i)}>
                {o.name}{o.sub && <span className="muted small"> {o.sub}</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
