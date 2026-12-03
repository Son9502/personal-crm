import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { del, get, patch, post } from '../api.ts'
import { friendlyDay } from '../dates.ts'
import type { Holiday, Occasion, OccasionKind } from '../types.ts'
import { useAction } from '../useAction.ts'
import { fmtDay } from '../prefs.ts'

interface Props {
  contactId: number
  occasions: Occasion[]
  onChanged: (message?: string) => void
  /** Group chats get holidays and custom occasions only: a group has many birthdays. */
  group?: boolean
}

export default function Occasions({ contactId, occasions, onChanged, group = false }: Props) {
  const [adding, setAdding] = useState(false)
  return (
    <section className="card stack">
      <div className="section-head">
        <h2>Occasions</h2>
        <button onClick={() => setAdding((v) => !v)}>{adding ? 'Cancel' : 'Add occasion'}</button>
      </div>
      {adding && (
        <AddOccasion contactId={contactId} group={group}
          onAdded={() => { setAdding(false); onChanged('Occasion added.') }} />
      )}
      {occasions.length === 0 && !adding && <p className="muted">No occasions yet.</p>}
      <ul className="plain stack">
        {occasions.map((o) => <OccasionRow key={`${o.id}-${o.lead_days}-${o.date}-${o.template}`}
          occasion={o} onChanged={onChanged} />)}
      </ul>
    </section>
  )
}

function OccasionRow({ occasion: o, onChanged }: { occasion: Occasion; onChanged: (m?: string) => void }) {
  const { run, busy, error } = useAction()
  const [editing, setEditing] = useState(false)
  const [date, setDate] = useState(o.date ?? '')
  const [label, setLabel] = useState(o.label)
  const [lead, setLead] = useState(String(o.lead_days))
  const [template, setTemplate] = useState(o.template ?? '')

  async function save(e: FormEvent) {
    e.preventDefault()
    const changes: Record<string, unknown> = {}
    if (o.kind !== 'holiday' && !o.shared_from && date !== o.date) changes.date = date
    if (o.kind === 'custom' && label !== o.label) changes.label = label
    if (Number(lead) !== o.lead_days) changes.lead_days = Number(lead)
    if (template !== (o.template ?? '')) changes.template = template
    if (Object.keys(changes).length === 0) { setEditing(false); return }
    const r = await run(() => patch<{ skipped_messages: number }>(`/occasions/${o.id}`, changes))
    if (r) {
      setEditing(false)
      onChanged(r.skipped_messages
        ? `Saved. ${r.skipped_messages} pending message(s) for the old date were skipped; Check for new drafts redrafts them.`
        : 'Saved.')
    }
  }

  async function remove() {
    const viaTag = o.source === 'tag'
    const shared = o.shared_from_contact
    if (!window.confirm(`Remove ${o.label}?` + (viaTag
      ? '\n\nThey get it through a tag, so this also stops the tag giving it back.'
      : shared ? `\n\nIt's shared from ${shared.name}; this stops sharing it (theirs stays).` : ''))) return
    const r = await run(() => del<{ skipped_messages: number }>(`/occasions/${o.id}`))
    if (r) onChanged(`Removed ${o.label}.`)
  }

  return (
    <li className="occasion">
      <div className="occasion-main">
        <div>
          <strong>{o.label}</strong>
          <span className="muted small"> · {o.kind}{o.source === 'tag' && ' (via tag)'}
            {o.shared_from_contact && <> (shared from <Link to={`/contacts/${o.shared_from_contact.id}`}>
              {o.shared_from_contact.name}</Link>)</>}</span>
          <div className="muted small">
            {o.next ? `next ${friendlyDay(o.next)}` : 'no date listed for the coming years'}
            {o.date && ` · ${fmtDay(o.date)}`} · drafted {o.lead_days} day(s) ahead
            {o.template && ' · custom template'}
          </div>
        </div>
        {!editing && (
          <div className="actions">
            <button disabled={busy} onClick={() => setEditing(true)}>Edit</button>
            <button className="danger-quiet" disabled={busy} onClick={remove}>Remove</button>
          </div>
        )}
      </div>
      {editing && (
        <form className="stack edit-box" onSubmit={save}>
          <div className="filters">
            {o.kind !== 'holiday' && !o.shared_from && (
              <div className="field">
                <label htmlFor={`occ-date-${o.id}`}>Date (MM-DD or YYYY-MM-DD)</label>
                <input id={`occ-date-${o.id}`} value={date} onChange={(e) => setDate(e.target.value)} />
              </div>
            )}
            {o.kind === 'custom' && (
              <div className="field">
                <label htmlFor={`occ-label-${o.id}`}>Label</label>
                <input id={`occ-label-${o.id}`} value={label} onChange={(e) => setLabel(e.target.value)} />
              </div>
            )}
            <div className="field">
              <label htmlFor={`occ-lead-${o.id}`}>Days ahead</label>
              <input id={`occ-lead-${o.id}`} type="number" min={0} max={365} value={lead}
                onChange={(e) => setLead(e.target.value)} />
            </div>
          </div>
          <div className="field">
            <label htmlFor={`occ-tpl-${o.id}`}>
              Template (optional; {'{first}'} {'{last}'} {'{name}'} {'{label}'} {'{greeting}'} {'{years}'}; empty = default)
            </label>
            <input id={`occ-tpl-${o.id}`} value={template} onChange={(e) => setTemplate(e.target.value)} />
          </div>
          {o.kind === 'holiday' && (
            <p className="muted small">A holiday's date comes from the holiday itself.</p>
          )}
          <div className="actions">
            <button className="primary" disabled={busy}>Save</button>
            <button type="button" disabled={busy} onClick={() => setEditing(false)}>Cancel</button>
          </div>
        </form>
      )}
      {error && <p className="error">{error}</p>}
    </li>
  )
}

function AddOccasion({ contactId, onAdded, group }: { contactId: number; onAdded: () => void; group: boolean }) {
  const { run, busy, error } = useAction()
  const [kind, setKind] = useState<OccasionKind>(group ? 'holiday' : 'birthday')
  const [date, setDate] = useState('')
  const [holiday, setHoliday] = useState('')
  const [label, setLabel] = useState('')
  const [lead, setLead] = useState('')
  const [holidays, setHolidays] = useState<Holiday[]>([])

  useEffect(() => { get<Holiday[]>('/holidays').then(setHolidays).catch(() => {}) }, [])

  async function submit(e: FormEvent) {
    e.preventDefault()
    const body: Record<string, unknown> = { kind }
    if (kind === 'holiday') body.holiday = holiday
    else body.date = date
    if (kind === 'custom') body.label = label
    if (lead !== '') body.lead_days = Number(lead)
    const made = await run(() => post(`/contacts/${contactId}/occasions`, body))
    if (made) onAdded()
  }

  return (
    <form className="stack edit-box" onSubmit={submit}>
      <div className="filters">
        <div className="field">
          <label htmlFor="add-kind">Kind</label>
          <select id="add-kind" value={kind} onChange={(e) => setKind(e.target.value as OccasionKind)}>
            {!group && <option value="birthday">Birthday</option>}
            {!group && <option value="anniversary">Anniversary</option>}
            <option value="holiday">Holiday</option>
            <option value="custom">Custom</option>
          </select>
        </div>
        {kind === 'holiday' ? (
          <div className="field">
            <label htmlFor="add-holiday">Holiday</label>
            <select id="add-holiday" required value={holiday} onChange={(e) => setHoliday(e.target.value)}>
              <option value="">Choose…</option>
              {holidays.map((h) => <option key={h.id} value={h.name}>{h.name}</option>)}
            </select>
          </div>
        ) : (
          <div className="field">
            <label htmlFor="add-date">Date (MM-DD, or YYYY-MM-DD with the year)</label>
            <input id="add-date" required value={date} onChange={(e) => setDate(e.target.value)}
              placeholder="06-02" />
          </div>
        )}
        {kind === 'custom' && (
          <div className="field">
            <label htmlFor="add-label">Label</label>
            <input id="add-label" required value={label} onChange={(e) => setLabel(e.target.value)}
              placeholder="Graduation" />
          </div>
        )}
        <div className="field">
          <label htmlFor="add-lead">Days ahead (optional)</label>
          <input id="add-lead" type="number" min={0} max={365} value={lead}
            onChange={(e) => setLead(e.target.value)} placeholder="3" />
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="actions"><button className="primary" disabled={busy}>Add</button></div>
    </form>
  )
}
