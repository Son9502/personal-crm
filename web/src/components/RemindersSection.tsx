import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { ApiError, del, get, patch, post } from '../api.ts'
import { whenText } from '../format.ts'
import type { Reminder } from '../types.ts'
import { useAction } from '../useAction.ts'
import { usePhotoIds } from '../photoIds.ts'
import Avatar from './Avatar.tsx'
import { fmtUtcDay } from '../prefs.ts'

const IN_DAYS: [number, string][] = [[0, 'Today'], [1, 'Tomorrow'], [3, 'In 3 days'], [7, 'In a week'],
  [14, 'In 2 weeks'], [30, 'In a month'], [-1, 'On a day…']]

/** One person's follow-up reminders: "ask how the interview went" on a given day. */
export default function RemindersSection({ contactId }: { contactId: number }) {
  const [rows, setRows] = useState<Reminder[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [showDone, setShowDone] = useState(false)
  const [text, setText] = useState('')
  const [inDays, setInDays] = useState(14)
  const [on, setOn] = useState('')
  const act = useAction()

  const load = useCallback(() => {
    get<Reminder[]>(`/reminders?contact_id=${contactId}&done=${showDone}`).then(setRows)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load reminders'))
  }, [contactId, showDone])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { load() }, [load])

  async function add(e: FormEvent) {
    e.preventDefault()
    const when = inDays < 0 ? { due_on: on } : { in_days: inDays }
    const r = await act.run(() => post(`/contacts/${contactId}/reminders`, { body: text, ...when }))
    if (r) { setText(''); load() }
  }

  async function setDone(r: Reminder, done: boolean) {
    if (await act.run(() => patch(`/reminders/${r.id}`, { done }))) load()
  }

  async function remove(r: Reminder) {
    if (!window.confirm(`Delete the reminder “${r.body}”?`)) return
    if (await act.run(() => del(`/reminders/${r.id}`))) load()
  }

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>Reminders</h2>
        <label className="check small"><input type="checkbox" checked={showDone}
          onChange={(e) => setShowDone(e.target.checked)} />Show done</label>
      </div>
      <form className="filters" onSubmit={add}>
        <div className="field grow">
          <label htmlFor="rem-text">Remind me to</label>
          <input id="rem-text" required value={text} onChange={(e) => setText(e.target.value)}
            placeholder="ask how the interview went" />
        </div>
        <div className="field">
          <label htmlFor="rem-when">When</label>
          <select id="rem-when" value={inDays} onChange={(e) => setInDays(Number(e.target.value))}>
            {IN_DAYS.map(([d, label]) => <option key={d} value={d}>{label}</option>)}
          </select>
        </div>
        {inDays < 0 && (
          <div className="field">
            <label htmlFor="rem-on">Day</label>
            <input id="rem-on" type="date" required value={on} onChange={(e) => setOn(e.target.value)} />
          </div>
        )}
        <button className="primary" disabled={act.busy || !text.trim()}>Add reminder</button>
      </form>
      {(act.error || error) && <p className="error">{act.error ?? error}</p>}
      {rows && rows.length === 0 && <p className="muted">No reminders{showDone ? '' : ' waiting'}.</p>}
      {rows && rows.length > 0 && <ReminderList rows={rows} busy={act.busy} onDone={setDone} onRemove={remove} />}
    </section>
  )
}

export function ReminderList({ rows, busy, onDone, onRemove, showName = false }: {
  rows: Reminder[]; busy: boolean; showName?: boolean
  onDone: (r: Reminder, done: boolean) => void; onRemove?: (r: Reminder) => void
}) {
  const photoIds = usePhotoIds()
  return (
    <ul className="plain timeline">
      {rows.map((r) => (
        <li key={r.id} className={r.done_at ? 'quiet' : undefined}>
          <span className={`small timeline-day ${!r.done_at && r.days_left < 0 ? 'warn-text' : 'muted'}`}>
            {r.done_at ? `done ${fmtUtcDay(r.done_at)}` : whenText(r.days_left)}
          </span>
          <span className="grow">
            {showName && <><Avatar id={r.contact_id} name={r.name} photoId={photoIds.get(r.contact_id)} size={22} />{' '}
              <Link to={`/contacts/${r.contact_id}`}>{r.name}</Link>: </>}
            {r.body}
          </span>
          <span className="actions small">
            {r.done_at
              ? <button className="link" disabled={busy} onClick={() => onDone(r, false)}>Not done</button>
              : <button disabled={busy} onClick={() => onDone(r, true)}>Done</button>}
            {onRemove && <button className="link" disabled={busy} onClick={() => onRemove(r)}>Delete</button>}
          </span>
        </li>
      ))}
    </ul>
  )
}
