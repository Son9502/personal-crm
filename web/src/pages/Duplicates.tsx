import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import { fmtDay, fmtUtcDay } from '../prefs.ts'
import type { Contact } from '../types.ts'
import { useAction } from '../useAction.ts'

/** People who look like the same person, and merging two into one: everything from one
 *  moves into the other (numbers, dates, notes, reminders, tags, messages), then it's deleted. */

interface Side {
  id: number
  name: string
  nickname: string | null
  handles: string[]
  birthday: string | null
  tags: string[]
  occasions: number
  messages: number
  notes: number
  reminders: number
  last_contact: string | null
}

interface Suggestion { a: Side; b: Side; score: number; reasons: string[]; keep: number }
interface Plan { keep: Side; other: Side; moves: string[]; kept: string[] }
interface Merged extends Plan { contact: { id: number; name: string }; sync_note: string | null }

function SideCard({ s, keep, onPick }: { s: Side; keep: boolean; onPick: () => void }) {
  return (
    <label className={`card stack dup-side${keep ? ' on' : ''}`}>
      <span className="dup-pick">
        <input type="radio" checked={keep} onChange={onPick} />
        <span>{keep ? 'Keep this one' : 'Merge into the other'}</span>
      </span>
      <Link to={`/contacts/${s.id}`} onClick={(e) => e.stopPropagation()}><strong>{s.name}</strong></Link>
      <span className="small muted">
        {s.nickname && <>“{s.nickname}” · </>}{s.handles.join(', ')}
      </span>
      <span className="small">
        {s.birthday ? <>Birthday {fmtDay(s.birthday)}</> : <span className="muted">No birthday</span>}
        {s.tags.length > 0 && <> · {s.tags.join(', ')}</>}
      </span>
      <span className="small muted">
        {s.messages} message(s) · {s.notes} note(s) and call(s) · {s.occasions} date(s)
        {s.reminders > 0 && <> · {s.reminders} reminder(s)</>} · last in touch {fmtUtcDay(s.last_contact)}
      </span>
    </label>
  )
}

function PlanView({ plan }: { plan: Plan }) {
  return (
    <div className="stack small">
      <p><strong>{plan.other.name}</strong> is deleted after everything moves to <strong>{plan.keep.name}</strong>:</p>
      {plan.moves.length > 0
        ? <ul className="dup-list">{plan.moves.map((m) => <li key={m}>{m}</li>)}</ul>
        : <p className="muted">Nothing to move (only their number or email).</p>}
      {plan.kept.length > 0 && (
        <>
          <p>Where both have something, {plan.keep.name}’s stays:</p>
          <ul className="dup-list muted">{plan.kept.map((k) => <li key={k}>{k}</li>)}</ul>
        </>
      )}
    </div>
  )
}

/** One pair: pick which to keep, see what merging does, merge or dismiss. */
function Pair({ a, b, initialKeep, reasons, onDone }: {
  a: Side; b: Side; initialKeep: number; reasons?: string[]
  onDone: (message: string, mergedInto?: number) => void
}) {
  const [keepId, setKeepId] = useState(initialKeep)
  const [plan, setPlan] = useState<Plan | null>(null)
  const act = useAction()
  const keep = keepId === a.id ? a : b
  const other = keepId === a.id ? b : a

  async function preview() {
    const p = await act.run(() => get<Plan>(`/contacts/${keep.id}/merge/${other.id}`))
    if (p) setPlan(p)
  }

  async function doMerge() {
    if (!window.confirm(`Merge ${other.name} into ${keep.name}? ${other.name} is deleted after; ` +
      'this can’t be undone.')) return
    const done = await act.run(() => post<Merged>(`/contacts/${keep.id}/merge`, { other_id: other.id }))
    if (done) {
      onDone(`Merged ${other.name} into ${keep.name}.` +
        (done.sync_note ? ` Their message counts update after the next sync: ${done.sync_note}.` : ''), keep.id)
    }
  }

  async function dismiss() {
    if (await act.run(() => post('/contacts/duplicates/dismiss', { a: a.id, b: b.id }))) {
      onDone(`${a.name} and ${b.name} won’t be suggested again.`)
    }
  }

  return (
    <li className="card stack">
      {reasons && <p className="small muted dup-why">Why: {reasons.join('; ')}</p>}
      <div className="dup-pair">
        <SideCard s={a} keep={keepId === a.id} onPick={() => { setKeepId(a.id); setPlan(null) }} />
        <SideCard s={b} keep={keepId === b.id} onPick={() => { setKeepId(b.id); setPlan(null) }} />
      </div>
      {plan && <PlanView plan={plan} />}
      {act.error && <p className="error">{act.error}</p>}
      <div className="actions">
        {plan
          ? <button className="primary" disabled={act.busy} onClick={doMerge}>Merge into {keep.name}</button>
          : <button className="primary" disabled={act.busy} onClick={preview}>Merge…</button>}
        {plan && <button disabled={act.busy} onClick={() => setPlan(null)}>Cancel</button>}
        {reasons && <button disabled={act.busy} onClick={dismiss}>Not the same person</button>}
      </div>
    </li>
  )
}

export default function Duplicates() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [found, setFound] = useState<Suggestion[] | null>(null)
  const [people, setPeople] = useState<Contact[]>([])
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [first, setFirst] = useState(params.get('keep') ?? '')
  const [second, setSecond] = useState('')
  const [manual, setManual] = useState<[Side, Side] | null>(null)

  const load = useCallback(async () => {
    try {
      const [d, c] = await Promise.all([get<Suggestion[]>('/contacts/duplicates'), get<Contact[]>('/contacts')])
      setFound(d); setPeople(c.filter((p) => p.kind === 'person')); setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load')
    }
  }, [])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const sorted = useMemo(() => [...people].sort((x, y) => x.name.localeCompare(y.name)), [people])

  function done(message: string, mergedInto?: number) {
    setFlash(message)
    setManual(null); setSecond('')
    if (params.get('keep') && mergedInto) { navigate(`/contacts/${mergedInto}`); return }
    void load()
  }

  async function pickPair(e: React.FormEvent) {
    e.preventDefault()
    try {
      const p = await get<Plan>(`/contacts/${first}/merge/${second}`)
      setManual([p.keep, p.other])
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load them')
    }
  }

  return (
    <main className="page">
      <p className="small"><Link to="/contacts">← All contacts</Link></p>
      <h1>Duplicates</h1>
      <p className="muted">People who look like the same person: the same name, words in another order, a typo,
        a nickname, an initial, or the same birthday. Merging keeps one and moves everything from the other into
        it (numbers and emails, dates, notes, calls, reminders, tags, messages), then deletes the other. You see
        what moves before anything changes.</p>
      {error && <p className="error">{error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      <section className="stack section-gap">
        <h2>Suggested</h2>
        {found === null && !error && <p className="muted">Looking…</p>}
        {found?.length === 0 && <p className="muted">No likely duplicates.</p>}
        <ul className="contact-list">
          {found?.map((d) => (
            <Pair key={`${d.a.id}-${d.b.id}`} a={d.a} b={d.b} initialKeep={d.keep} reasons={d.reasons} onDone={done} />
          ))}
        </ul>
      </section>

      <section className="card stack section-gap">
        <h2>Merge two people yourself</h2>
        <form className="filters" onSubmit={pickPair}>
          <div className="field grow">
            <label htmlFor="dup-a">Keep</label>
            <select id="dup-a" value={first} onChange={(e) => { setFirst(e.target.value); setManual(null) }} required>
              <option value="">Choose…</option>
              {sorted.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.handle})</option>)}
            </select>
          </div>
          <div className="field grow">
            <label htmlFor="dup-b">Merge in (deleted after)</label>
            <select id="dup-b" value={second} onChange={(e) => { setSecond(e.target.value); setManual(null) }} required>
              <option value="">Choose…</option>
              {sorted.filter((p) => String(p.id) !== first).map((p) =>
                <option key={p.id} value={p.id}>{p.name} ({p.handle})</option>)}
            </select>
          </div>
          <button disabled={!first || !second}>Compare</button>
        </form>
        {manual && (
          <ul className="contact-list">
            <Pair key={`${manual[0].id}-${manual[1].id}`} a={manual[0]} b={manual[1]} initialKeep={manual[0].id}
              onDone={done} />
          </ul>
        )}
      </section>
    </main>
  )
}
