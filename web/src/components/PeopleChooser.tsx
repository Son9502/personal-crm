import { useId, useMemo, useState } from 'react'
import { fmtUtcDay } from '../prefs.ts'
import type { Contact } from '../types.ts'
import { usePaged } from '../usePaged.ts'
import Pager from './Pager.tsx'

type Show = 'everyone' | 'person' | 'group'

const IN_TOUCH = [
  { months: 0, label: 'Any time' }, { months: 1, label: 'The last month' },
  { months: 3, label: 'The last 3 months' }, { months: 6, label: 'The last 6 months' },
  { months: 12, label: 'The last 12 months' },
] as const

/** "2026-12-01 18:04:00" (UTC) is within the last `months` months. */
function since(last: string | null, months: number): boolean {
  if (!months) return true
  if (!last) return false
  const cutoff = new Date()
  cutoff.setMonth(cutoff.getMonth() - months)
  return new Date(`${last.replace(' ', 'T')}Z`) >= cutoff
}

function matches(c: Contact, needle: string): boolean {
  if (!needle) return true
  const digits = needle.replace(/\D/g, '')
  return c.name.toLowerCase().includes(needle) || (c.nickname ?? '').toLowerCase().includes(needle)
    || (c.notes ?? '').toLowerCase().includes(needle)
    || [c.handle, ...(c.other_handles ?? [])].some((h) => h.toLowerCase().includes(needle)
      || (digits.length >= 3 && h.replace(/\D/g, '').includes(digits)))
}

/** Pick many people from a list, like importing contacts: search, filters, select all
 *  (everyone matching, across pages), and ticks that stay while you search. Nobody is
 *  ticked to start with. `listKey` keeps this list's page size. The tag pages leave you
 *  out (tags do nothing for you; add yourself from your own page if you want). */
export default function PeopleChooser({ contacts, picked, onChange, listKey, caption }: {
  contacts: Contact[]
  picked: number[]
  onChange: (ids: number[]) => void
  listKey: string
  caption: string
}) {
  const id = useId()
  const [q, setQ] = useState('')
  const [months, setMonths] = useState(0)
  const [show, setShow] = useState<Show>('everyone')
  const [untagged, setUntagged] = useState(false)
  const [tag, setTag] = useState('')
  const [withBirthday, setWithBirthday] = useState(false)

  const needle = q.trim().toLowerCase()
  const tagNames = useMemo(() => [...new Set(contacts.flatMap((c) => c.tags))].sort((a, b) => a.localeCompare(b)),
    [contacts])
  const shown = useMemo(() => contacts.filter((c) =>
    matches(c, needle) && since(c.last_contact, months)
    && (show === 'everyone' || c.kind === show)
    && (!tag || c.tags.includes(tag))
    && (!untagged || c.tags.length === 0)
    && (!withBirthday || c.has_birthday)), [contacts, needle, months, show, tag, untagged, withBirthday])
  const paged = usePaged(shown, listKey, `${needle}|${months}|${show}|${tag}|${untagged}|${withBirthday}`)
  const chosen = new Set(picked)
  const allShownPicked = shown.length > 0 && shown.every((c) => chosen.has(c.id))

  function toggle(cid: number, on: boolean) {
    onChange(on ? [...picked, cid] : picked.filter((i) => i !== cid))
  }
  function pickShown(on: boolean) {
    const ids = new Set(shown.map((c) => c.id))
    onChange(on ? [...new Set([...picked, ...ids])] : picked.filter((i) => !ids.has(i)))
  }

  return (
    <fieldset className="plain-fieldset stack">
      <legend className="muted small">{caption}</legend>
      <div className="filters">
        <div className="field grow">
          <label htmlFor={`${id}-q`}>Search</label>
          <input id={`${id}-q`} type="search" value={q} autoComplete="off"
            placeholder="Name, nickname, number or about" onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') e.preventDefault() }} />
        </div>
        <div className="field">
          <label htmlFor={`${id}-touch`}>In touch in</label>
          <select id={`${id}-touch`} value={months} onChange={(e) => setMonths(Number(e.target.value))}>
            {IN_TOUCH.map((o) => <option key={o.months} value={o.months}>{o.label}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${id}-show`}>Show</label>
          <select id={`${id}-show`} value={show} onChange={(e) => setShow(e.target.value as Show)}>
            <option value="everyone">People and group chats</option>
            <option value="person">People only</option>
            <option value="group">Group chats only</option>
          </select>
        </div>
        {tagNames.length > 0 && (
          <div className="field">
            <label htmlFor={`${id}-tag`}>Tag</label>
            <select id={`${id}-tag`} value={tag} onChange={(e) => { setTag(e.target.value); if (e.target.value) setUntagged(false) }}>
              <option value="">Any tag</option>
              {tagNames.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
        )}
        <label className="check"><input type="checkbox" checked={untagged}
          onChange={(e) => { setUntagged(e.target.checked); if (e.target.checked) setTag('') }} />No tags yet</label>
        <label className="check"><input type="checkbox" checked={withBirthday}
          onChange={(e) => setWithBirthday(e.target.checked)} />Has a birthday</label>
      </div>

      <div className="actions small">
        <span>{shown.length} shown · <strong>{picked.length} picked</strong></span>
        <button type="button" className="link" disabled={shown.length === 0 || allShownPicked}
          onClick={() => pickShown(true)}>{tag && !needle && !months && show === 'everyone' && !withBirthday
            ? `Select everyone tagged ${tag}` : `Select all ${shown.length === contacts.length ? '' : 'shown'}`}</button>
        <button type="button" className="link" disabled={picked.length === 0}
          onClick={() => (needle || months || show !== 'everyone' || tag || untagged || withBirthday
            ? pickShown(false) : onChange([]))}>Select none</button>
      </div>

      {contacts.length === 0 ? <p className="muted">Nobody to add.</p> : shown.length === 0 ? (
        <p className="muted">Nobody matches.</p>
      ) : (
        <>
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr><th aria-label="Pick"></th><th>Name</th><th>Number / email</th><th>Tags</th><th>Last in touch</th></tr>
              </thead>
              <tbody>
                {paged.rows.map((c) => (
                  <tr key={c.id}>
                    <td><input type="checkbox" aria-label={`Pick ${c.name}`} checked={chosen.has(c.id)}
                      onChange={(e) => toggle(c.id, e.target.checked)} /></td>
                    <td>
                      {c.name}{c.nickname && <span className="muted"> ({c.nickname})</span>}
                      {c.is_me && <span className="badge">you</span>}
                      {c.kind === 'group' && <span className="badge">group</span>}
                      {c.notes && <div className="muted small about-line">{c.notes}</div>}
                    </td>
                    <td className="muted">{c.kind === 'group' ? 'Group chat' : c.handle}</td>
                    <td>{c.tags.map((t) => <span key={t} className="badge">{t}</span>)}</td>
                    <td className="muted">{fmtUtcDay(c.last_contact)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager paged={paged} noun="people" />
        </>
      )}
    </fieldset>
  )
}
