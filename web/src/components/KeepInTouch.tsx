import { useState, type FormEvent } from 'react'
import { patch } from '../api.ts'
import { daysFromToday, INTERVALS, sentence, whenText } from '../format.ts'
import type { ContactDetail } from '../types.ts'
import { useAction } from '../useAction.ts'
import { fmtDay } from '../prefs.ts'

/** How often to reach out to someone, whether they're due, and snoozing. */
export default function KeepInTouch({ contact, onChanged }: { contact: ContactDetail; onChanged: (m: string) => void }) {
  const k = contact.keep_in_touch
  const [editing, setEditing] = useState(false)
  const [choice, setChoice] = useState(k.own_every_days === null ? 'tags' : String(k.own_every_days))
  const [custom, setCustom] = useState('')
  const act = useAction()

  async function save(body: object, message: string) {
    const r = await act.run(() => patch(`/contacts/${contact.id}/keep-in-touch`, body))
    if (r) { setEditing(false); onChanged(message) }
  }

  function saveInterval(e: FormEvent) {
    e.preventDefault()
    const every = choice === 'tags' ? null : choice === 'custom' ? Number(custom) : Number(choice)
    void save({ every_days: every }, 'Saved.')
  }

  const status = k.snoozed_until ? `Snoozed until ${fmtDay(k.snoozed_until)}.`
    : k.due ? `Due: ${k.summary}.`
      : k.due_in !== null ? `Next due ${whenText(k.due_in)}.` : null

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>Keep in touch</h2>
        <button className="link small" onClick={() => setEditing((v) => !v)}>{editing ? 'Cancel' : 'Change'}</button>
      </div>
      <p>
        {k.own_every_days === 0 ? 'No reach-out reminders for them.'
          : k.every_days ? <>Reach out <strong>{k.every_text}</strong>
            {k.every_from !== 'their own' && <span className="muted"> (from {k.every_from})</span>}.</>
            : <span className="muted">{k.holiday_only ? 'No interval set.'
              : 'No interval set; reminders only if it’s well past your usual rhythm.'}</span>}
        {status && <> <span className={k.due ? 'warn-text' : 'muted'}>{status}</span></>}
      </p>
      {k.holiday_only && !k.due && <p className="small muted">{sentence(k.holiday_only)}. They're
        nudged once it's been 3 months (not just before a holiday or their birthday).</p>}
      {editing && (
        <form className="filters edit-box" onSubmit={saveInterval}>
          <div className="field">
            <label htmlFor="kit-every">How often</label>
            <select id="kit-every" value={choice} onChange={(e) => setChoice(e.target.value)}>
              <option value="tags">Go by their tags</option>
              {INTERVALS.map(([d, label]) => <option key={d} value={String(d)}>{label}</option>)}
              <option value="custom">Every … days</option>
              <option value="0">Off: never remind me</option>
            </select>
          </div>
          {choice === 'custom' && (
            <div className="field">
              <label htmlFor="kit-days">Days</label>
              <input id="kit-days" type="number" min={1} max={3650} required value={custom}
                onChange={(e) => setCustom(e.target.value)} />
            </div>
          )}
          <button className="primary" disabled={act.busy}>Save</button>
        </form>
      )}
      {k.own_every_days !== 0 && (
        <div className="actions small">
          {k.snoozed_until
            ? <button disabled={act.busy} onClick={() => save({ snoozed_until: null }, 'Snooze off.')}>Stop snoozing</button>
            : <>
              <span className="muted">Snooze reach-out reminders:</span>
              {([[7, '1 week'], [14, '2 weeks'], [30, '1 month']] as const).map(([d, label]) => (
                <button key={d} disabled={act.busy}
                  onClick={() => save({ snoozed_until: daysFromToday(d) }, `Snoozed for ${label}.`)}>{label}</button>
              ))}
            </>}
        </div>
      )}
      {act.error && <p className="error">{act.error}</p>}
    </section>
  )
}
