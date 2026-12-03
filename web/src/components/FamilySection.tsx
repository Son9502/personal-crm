import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { ApiError, del, get, patch, post } from '../api.ts'
import { fmtDay } from '../prefs.ts'
import type { Contact, Relative } from '../types.ts'
import { useAction } from '../useAction.ts'
import ContactPicker from './ContactPicker.tsx'

const SUGGESTED = ['partner', 'wife', 'husband', 'son', 'daughter', 'child', 'mom', 'dad', 'brother', 'sister']

/** Someone's family: other contacts (linked both ways) or people who aren't contacts,
 *  with birthdays. Partners can share an anniversary. */
export default function FamilySection({ contactId, name, onChanged }: {
  contactId: number; name: string; onChanged: (message?: string) => void
}) {
  const [rows, setRows] = useState<Relative[] | null>(null)
  const [people, setPeople] = useState<Contact[]>([])
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [relation, setRelation] = useState('')
  const [isContact, setIsContact] = useState(true)
  const [picked, setPicked] = useState<number[]>([])
  const [newName, setNewName] = useState('')
  const [birthday, setBirthday] = useState('')
  const act = useAction()

  const load = useCallback(() => {
    get<Relative[]>(`/contacts/${contactId}/family`).then(setRows)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load family'))
  }, [contactId])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { load() }, [load])

  function startAdding() {
    setAdding(true)
    if (people.length === 0) {
      get<Contact[]>('/contacts').then((c) => setPeople(c.filter((p) => p.kind === 'person' && p.id !== contactId)))
        .catch(() => {})
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault()
    const body = isContact
      ? { relation, other_id: picked[0] }
      : { relation, name: newName, birthday: birthday || null }
    if (await act.run(() => post(`/contacts/${contactId}/family`, body))) {
      setAdding(false); setRelation(''); setPicked([]); setNewName(''); setBirthday('')
      load(); onChanged()   // a partner's anniversary may now be shared
    }
  }

  async function share(r: Relative, on: boolean) {
    if (await act.run(() => patch(`/family/${r.id}`, { share_anniversary: on }))) { load(); onChanged() }
  }

  async function remove(r: Relative) {
    if (!window.confirm(`Remove ${r.name} as ${name}’s ${r.word}?` +
      (r.other_id ? ' (Both their pages stop showing the link.)' : ''))) return
    if (await act.run(() => del(`/family/${r.id}`))) { load(); onChanged() }
  }

  const canAdd = relation.trim() && (isContact ? picked.length === 1 : newName.trim())

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>Family</h2>
        {!adding && <button onClick={startAdding}>Add someone</button>}
      </div>
      {error && <p className="error">{error}</p>}
      {rows?.length === 0 && !adding && (
        <p className="muted">No one yet. Add a partner, children, parents or anyone else; children don’t need
          to be contacts. Their birthdays show in the digest and on the calendar.</p>
      )}
      {rows && rows.length > 0 && (
        <ul className="plain stack">
          {rows.map((r) => (
            <li key={r.id} className="section-head family-row">
              <div>
                <span className="muted">{r.word.charAt(0).toUpperCase() + r.word.slice(1)}</span>{' '}
                {r.other_id ? <Link to={`/contacts/${r.other_id}`}><strong>{r.name}</strong></Link> : <strong>{r.name}</strong>}
                <div className="small muted">
                  {r.birthday
                    ? <>Birthday {fmtDay(r.birthday, r.birthday.length > 5)}{r.turns ? `, turns ${r.turns} on ${fmtDay(r.next_birthday, false)}` : ''}</>
                    : r.other_id ? 'No birthday on their page' : 'No birthday'}
                </div>
                {r.share_anniversary !== null && (
                  <label className="check small">
                    <input type="checkbox" checked={r.share_anniversary} disabled={act.busy}
                      onChange={(e) => share(r, e.target.checked)} />
                    Share an anniversary (if only one of them has one, both get a message)
                  </label>
                )}
              </div>
              <button className="link small" disabled={act.busy} onClick={() => remove(r)}>Remove</button>
            </li>
          ))}
        </ul>
      )}
      {adding && (
        <form className="stack edit-box" onSubmit={add}>
          <div className="filters">
            <div className="field">
              <label htmlFor="fam-rel">{name}’s…</label>
              <input id="fam-rel" list="fam-words" required value={relation} placeholder="wife, son, mom, best friend"
                onChange={(e) => setRelation(e.target.value)} />
              <datalist id="fam-words">{SUGGESTED.map((w) => <option key={w} value={w} />)}</datalist>
            </div>
            <label className="check"><input type="radio" checked={isContact} onChange={() => setIsContact(true)} />
              One of my contacts</label>
            <label className="check"><input type="radio" checked={!isContact} onChange={() => setIsContact(false)} />
              Not a contact</label>
          </div>
          {isContact ? (
            <ContactPicker contacts={people} picked={picked} label="Who"
              onChange={(ids) => setPicked(ids.slice(-1))} />
          ) : (
            <div className="filters">
              <div className="field grow">
                <label htmlFor="fam-name">Name</label>
                <input id="fam-name" required value={newName} onChange={(e) => setNewName(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="fam-bday">Birthday (optional: YYYY-MM-DD or MM-DD)</label>
                <input id="fam-bday" value={birthday} placeholder="2021-12-04"
                  onChange={(e) => setBirthday(e.target.value)} />
              </div>
            </div>
          )}
          {act.error && <p className="error">{act.error}</p>}
          <div className="actions">
            <button className="primary" disabled={act.busy || !canAdd}>Add</button>
            <button type="button" onClick={() => setAdding(false)}>Cancel</button>
          </div>
        </form>
      )}
      {!adding && act.error && <p className="error">{act.error}</p>}
    </section>
  )
}
