import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ApiError, del, get, patch, post } from '../api.ts'
import { fmtDay } from '../prefs.ts'
import type { GiftIdea } from '../types.ts'
import { useAction } from '../useAction.ts'

/** Gift ideas for one person. The digest lists the ones not given yet two weeks and one
 *  week before their birthday. */
export default function GiftsSection({ contactId, name }: { contactId: number; name: string }) {
  const [ideas, setIdeas] = useState<GiftIdea[] | null>(null)
  const [soon, setSoon] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [showGiven, setShowGiven] = useState(false)
  const act = useAction()

  const load = useCallback(() => {
    get<{ ideas: GiftIdea[]; birthday_in_days: number | null }>(`/contacts/${contactId}/gifts`)
      .then((r) => { setIdeas(r.ideas); setSoon(r.birthday_in_days) })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load gift ideas'))
  }, [contactId])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { load() }, [load])

  async function add(e: FormEvent) {
    e.preventDefault()
    if (await act.run(() => post(`/contacts/${contactId}/gifts`, { body: text }))) { setText(''); load() }
  }

  async function given(g: GiftIdea, on: boolean) {
    if (await act.run(() => patch(`/gifts/${g.id}`, { given: on }))) load()
  }

  async function remove(g: GiftIdea) {
    if (!window.confirm(`Delete the gift idea “${g.body}”?`)) return
    if (await act.run(() => del(`/gifts/${g.id}`))) load()
  }

  const open = (ideas ?? []).filter((g) => !g.given_on)
  const done = (ideas ?? []).filter((g) => g.given_on)

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>Gift ideas</h2>
        {done.length > 0 && (
          <label className="check small"><input type="checkbox" checked={showGiven}
            onChange={(e) => setShowGiven(e.target.checked)} />Show given ({done.length})</label>
        )}
      </div>
      {soon !== null && open.length > 0 && (
        <p className="note small">{name}’s birthday is {soon === 0 ? 'today' : soon === 1 ? 'tomorrow' : `in ${soon} days`}.</p>
      )}
      {error && <p className="error">{error}</p>}
      <form className="filters" onSubmit={add}>
        <div className="field grow">
          <label htmlFor="gift-text">Idea</label>
          <input id="gift-text" required value={text} maxLength={500} placeholder="the new Le Guin book"
            onChange={(e) => setText(e.target.value)} />
        </div>
        <button className="primary" disabled={act.busy || !text.trim()}>Add</button>
      </form>
      {act.error && <p className="error">{act.error}</p>}
      {ideas && open.length === 0 && <p className="muted small">No ideas waiting. The digest lists them two weeks and
        one week before {name}’s birthday.</p>}
      <ul className="plain stack">
        {[...open, ...(showGiven ? done : [])].map((g) => (
          <li key={g.id} className={`section-head${g.given_on ? ' quiet' : ''}`}>
            <label className="check">
              <input type="checkbox" checked={!!g.given_on} disabled={act.busy}
                onChange={(e) => given(g, e.target.checked)} aria-label={`Given: ${g.body}`} />
              <span>{g.body}{g.given_on && <span className="muted small"> · given {fmtDay(g.given_on)}</span>}</span>
            </label>
            <button className="link small" disabled={act.busy} onClick={() => remove(g)}>Delete</button>
          </li>
        ))}
      </ul>
      {open.length > 0 && <p className="muted small">Tick one when you’ve given it; it stays here (under Show given)
        so you don’t give it twice.</p>}
    </section>
  )
}
