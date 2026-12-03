import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ApiError, del, get, patch, post } from '../api.ts'
import type { TimelineItem } from '../types.ts'
import { useAction } from '../useAction.ts'
import { fmtDay } from '../prefs.ts'

const TOUCH_WORDS = { call: 'Call', 'in-person': 'In person', other: 'In touch' } as const

/** Dated notes about someone, with the calls and catch-ups you logged, newest first. */
export default function NotesSection({ contactId, onChanged }: { contactId: number; onChanged: () => void }) {
  const [items, setItems] = useState<TimelineItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [noteDay, setNoteDay] = useState('')
  const [logging, setLogging] = useState(false)
  const [kind, setKind] = useState<'call' | 'in-person' | 'other'>('call')
  const [touchDay, setTouchDay] = useState('')
  const [touchNote, setTouchNote] = useState('')
  const [editing, setEditing] = useState<number | null>(null)
  const [editText, setEditText] = useState('')
  const act = useAction()

  const load = useCallback(() => {
    get<TimelineItem[]>(`/contacts/${contactId}/notes`).then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load notes'))
  }, [contactId])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { load() }, [load])

  const done = () => { load(); onChanged() }

  async function addNote(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => post(`/contacts/${contactId}/notes`, { body: text, day: noteDay || null }))
    if (r) { setText(''); setNoteDay(''); done() }
  }

  async function logTouch(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => post(`/contacts/${contactId}/touches`,
      { kind, day: touchDay || null, note: touchNote || null }))
    if (r) { setLogging(false); setTouchDay(''); setTouchNote(''); done() }
  }

  async function saveEdit(e: FormEvent, id: number) {
    e.preventDefault()
    const r = await act.run(() => patch(`/notes/${id}`, { body: editText }))
    if (r) { setEditing(null); done() }
  }

  async function remove(item: TimelineItem) {
    const what = item.type === 'note' ? 'this note' : `this ${TOUCH_WORDS[item.kind ?? 'other'].toLowerCase()}`
    if (!window.confirm(`Delete ${what}?`)) return
    const r = await act.run(() => del(item.type === 'note' ? `/notes/${item.id}` : `/touches/${item.id}`))
    if (r) done()
  }

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>Notes</h2>
        <button onClick={() => setLogging((v) => !v)}>{logging ? 'Cancel' : 'Log a call or catch-up'}</button>
      </div>
      <p className="muted small">What’s new with them. The latest note comes with their reach-out reminder.</p>

      {logging && (
        <form className="stack edit-box" onSubmit={logTouch}>
          <p className="muted small">For time together Messages can’t see. It counts as being in touch.</p>
          <div className="filters">
            <div className="field">
              <label htmlFor="touch-kind">What</label>
              <select id="touch-kind" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
                <option value="call">Call</option>
                <option value="in-person">In person</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="touch-day">Day (default today)</label>
              <input id="touch-day" type="date" value={touchDay} onChange={(e) => setTouchDay(e.target.value)} />
            </div>
            <div className="field grow">
              <label htmlFor="touch-note">About (optional)</label>
              <input id="touch-note" value={touchNote} onChange={(e) => setTouchNote(e.target.value)} />
            </div>
          </div>
          <div className="actions"><button className="primary" disabled={act.busy}>Log it</button></div>
        </form>
      )}

      <form className="filters" onSubmit={addNote}>
        <div className="field grow">
          <label htmlFor="note-text">New note</label>
          <input id="note-text" required value={text} onChange={(e) => setText(e.target.value)}
            placeholder="Started a new job at the library" />
        </div>
        <div className="field">
          <label htmlFor="note-day">Day (default today)</label>
          <input id="note-day" type="date" value={noteDay} onChange={(e) => setNoteDay(e.target.value)} />
        </div>
        <button className="primary" disabled={act.busy || !text.trim()}>Add note</button>
      </form>
      {(act.error || error) && <p className="error">{act.error ?? error}</p>}

      {items && items.length === 0 && <p className="muted">No notes yet.</p>}
      {items && items.length > 0 && (
        <ul className="plain timeline">
          {items.map((item) => (
            <li key={`${item.type}-${item.id}`}>
              <span className="muted small timeline-day">{fmtDay(item.day)}</span>
              {editing === item.id && item.type === 'note' ? (
                <form className="filters grow" onSubmit={(e) => saveEdit(e, item.id)}>
                  <div className="field grow">
                    <label htmlFor={`edit-note-${item.id}`} className="visually-hidden">Note</label>
                    <input id={`edit-note-${item.id}`} required value={editText} autoFocus
                      onChange={(e) => setEditText(e.target.value)} />
                  </div>
                  <button className="primary" disabled={act.busy}>Save</button>
                  <button type="button" onClick={() => setEditing(null)}>Cancel</button>
                </form>
              ) : (
                <span className="grow">
                  {item.type === 'touch' && <span className="badge">{TOUCH_WORDS[item.kind ?? 'other']}</span>}
                  {item.body && <> {item.body}</>}
                </span>
              )}
              {editing !== item.id && (
                <span className="actions small">
                  {item.type === 'note' && <button className="link" onClick={() => {
                    setEditing(item.id); setEditText(item.body ?? '') }}>Edit</button>}
                  <button className="link" disabled={act.busy} onClick={() => remove(item)}>Delete</button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
