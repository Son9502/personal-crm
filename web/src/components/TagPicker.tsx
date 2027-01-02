import { useId, useState, type KeyboardEvent } from 'react'

const SHOWN = 24   // this many suggestions before "Show all"

/** Pick tags (or an event's labels) from the ones you have, or type a new one. The
 *  chosen ones show as chips with a remove button; the rest of yours are chips to tap.
 *  Typing narrows them; Enter or a comma adds what you typed. Case aside, each once, in
 *  the spelling you already use. */
export default function TagPicker({ label, value, onChange, options, placeholder, noun = 'tag' }: {
  label: string
  value: string[]
  onChange: (next: string[]) => void
  /** Yours already (the tag list, or the labels on other events). */
  options: string[]
  placeholder?: string
  noun?: string
}) {
  const id = useId()
  const [text, setText] = useState('')
  const [all, setAll] = useState(false)
  const chosen = new Set(value.map((v) => v.toLowerCase()))
  const needle = text.trim().toLowerCase()
  const rest = options.filter((o) => !chosen.has(o.toLowerCase()) && o.toLowerCase().includes(needle))
  const shown = all || needle ? rest : rest.slice(0, SHOWN)

  function add(raw: string) {
    const name = raw.replace(/,/g, ' ').split(/\s+/).filter(Boolean).join(' ')
    if (!name) return
    if (!chosen.has(name.toLowerCase())) {
      onChange([...value, options.find((o) => o.toLowerCase() === name.toLowerCase()) ?? name])
    }
    setText('')
  }

  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault()
      add(text)
    } else if (e.key === 'Backspace' && !text && value.length) {
      onChange(value.slice(0, -1))
    }
  }

  return (
    <div className="field tag-picker">
      <label htmlFor={`${id}-new`}>{label}</label>
      {value.length > 0 && (
        <ul className="plain tag-chips" aria-label={`Chosen ${noun}s`}>
          {value.map((v) => (
            <li key={v} className="badge tag-chip">{v}
              <button type="button" className="tag-chip-x" aria-label={`Remove ${v}`}
                onClick={() => onChange(value.filter((x) => x !== v))}>×</button>
            </li>
          ))}
        </ul>
      )}
      <div className="tag-picker-new">
        <input id={`${id}-new`} value={text} autoComplete="off" onChange={(e) => setText(e.target.value)}
          onKeyDown={onKey} onBlur={() => { if (needle && (rest.length === 0 || rest.some((o) => o.toLowerCase() === needle))) add(text) }}
          placeholder={placeholder ?? (options.length ? `Pick below or type a new ${noun}` : `Type a ${noun}, then Enter`)} />
        <button type="button" aria-label={`Add ${noun}`} disabled={!text.trim()} onClick={() => add(text)}>Add</button>
      </div>
      {needle && !options.some((o) => o.toLowerCase() === needle) && !chosen.has(needle) && (
        <p className="muted small">Enter or Add makes “{text.trim()}” a new {noun}.</p>
      )}
      {shown.length > 0 && (
        <div className="tag-suggest" role="group" aria-label={`Your ${noun}s`}>
          {shown.map((o) => (
            <button key={o} type="button" className="badge tag-option" onClick={() => add(o)}>+ {o}</button>
          ))}
          {!all && !needle && rest.length > SHOWN && (
            <button type="button" className="link small" onClick={() => setAll(true)}>
              Show all {rest.length}</button>
          )}
        </div>
      )}
    </div>
  )
}

