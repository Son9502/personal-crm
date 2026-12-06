import { useCallback, useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get, patch, post } from '../api.ts'
import RecentNotes from '../components/RecentNotes.tsx'
import { ReminderList } from '../components/RemindersSection.tsx'
import { daysFromToday, whenText } from '../format.ts'
import type { DueRow, Reminder, Tag } from '../types.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'
import { fmtDay } from '../prefs.ts'
import { PrefsContext } from '../prefsContext.ts'

/** Who to reach out to (past how often you want to talk, or well past your usual rhythm)
 *  and the follow-up reminders that are due. */
export default function ReachOut() {
  const [due, setDue] = useState<DueRow[] | null>(null)
  const [follow, setFollow] = useState<Reminder[]>([])
  const [tagList, setTagList] = useState<Tag[]>([])
  const [everyone, setEveryone] = useState(false)
  const [tag, setTag] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const act = useAction()

  const load = useCallback(async () => {
    try {
      const q = new URLSearchParams({ all: String(everyone) })
      if (tag) q.set('tag', tag)
      const [d, r, t] = await Promise.all([get<DueRow[]>(`/due?${q}`), get<Reminder[]>('/reminders'),
        get<Tag[]>('/tags')])
      setDue(d); setFollow(r); setTagList(t); setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load')
    }
  }, [everyone, tag])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const changed = (m: string) => { setFlash(m); void load() }

  async function snooze(r: DueRow, days: number) {
    const ok = await act.run(() => patch(`/contacts/${r.id}/keep-in-touch`, { snoozed_until: daysFromToday(days) }))
    if (ok) changed(`${r.name}: snoozed for ${days} days.`)
  }

  async function touched(r: DueRow, kind: 'call' | 'in-person') {
    const ok = await act.run(() => post(`/contacts/${r.id}/touches`, { kind }))
    if (ok) changed(`${r.name}: logged ${kind === 'call' ? 'a call' : 'a catch-up in person'} today.`)
  }

  async function setDone(r: Reminder, done: boolean) {
    if (await act.run(() => patch(`/reminders/${r.id}`, { done }))) changed(done ? 'Done.' : 'Opened again.')
  }

  const paged = usePaged(due ?? [], 'reach-out', `${tag}|${everyone}`)
  const dueNow = follow.filter((r) => r.days_left <= 0)
  const upcoming = follow.filter((r) => r.days_left > 0)
  const withInterval = tagList.filter((t) => t.every_days)
  const reachOutOff = useContext(PrefsContext).info?.values.reach_out === 'off'

  return (
    <main className="page">
      <h1>Reach out</h1>
      <p className="muted">
        Who it’s been a while with: longer than how often you want to talk (set on a tag or a
        person), or at least twice your usual gap. A message either way, or a call or catch-up
        you log here, counts as being in touch.
      </p>
      {reachOutOff && (
        <p className="note">Reach-out reminders are off for everyone (<Link to="/settings">Settings</Link>). Your own
          follow-up reminders below still work.</p>
      )}
      {error && <p className="error">{error}</p>}
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      <section className="card stack section-gap">
        <h2>Reminders</h2>
        {dueNow.length === 0 && <p className="muted">Nothing due.</p>}
        {dueNow.length > 0 && <ReminderList rows={dueNow} busy={act.busy} onDone={setDone} showName />}
        {upcoming.length > 0 && (
          <details>
            <summary className="small">Coming up ({upcoming.length})</summary>
            <ReminderList rows={upcoming} busy={act.busy} onDone={setDone} showName />
          </details>
        )}
        <p className="muted small">Add one from a person’s page.</p>
      </section>

      <RecentNotes />

      <section className="stack section-gap">
        <div className="filters toolbar">
          <div className="field">
            <label htmlFor="due-tag">Tag</label>
            <select id="due-tag" value={tag} onChange={(e) => setTag(e.target.value)}>
              <option value="">Everyone</option>
              {tagList.map((t) => <option key={t.id} value={t.name}>{t.name}</option>)}
            </select>
          </div>
          <label className="check"><input type="checkbox" checked={everyone}
            onChange={(e) => setEveryone(e.target.checked)} />Also show who isn’t due yet</label>
        </div>
        {withInterval.length === 0 && (
          <p className="note small">No tag has an interval yet. Set one on a tag’s page (e.g. close
            friends every month), or on a person’s page.</p>
        )}
        {due && due.length === 0 && <p className="muted empty">{everyone ? 'Nobody has an interval or a usual rhythm yet.' : 'Nobody’s due.'}</p>}
        <Pager paged={paged} noun="people" />
        <ul className="contact-list">
          {paged.rows.map((r) => (
            <li key={r.id} className={`card stack due-row${r.due ? '' : ' quiet'}`}>
              <div className="section-head">
                <div>
                  <Link to={`/contacts/${r.id}`}><strong>{r.name}</strong></Link>
                  {r.kind === 'group' && <span className="badge">group</span>}
                  <div className="small">
                    {r.due ? <span className="warn-text">{r.summary}</span>
                      : r.snoozed_until ? <span className="muted">Snoozed until {fmtDay(r.snoozed_until)}</span>
                        : r.due_in !== null && <span className="muted">Due {whenText(r.due_in)}</span>}
                    {r.who_starts && <span className="muted"> · {r.who_starts}</span>}
                    {r.open_reminders > 0 && <span className="muted"> · {r.open_reminders} reminder(s)</span>}
                  </div>
                </div>
                {r.due && (
                  <div className="actions small">
                    <button disabled={act.busy} onClick={() => touched(r, 'call')}>Called</button>
                    <button disabled={act.busy} onClick={() => touched(r, 'in-person')}>Saw them</button>
                    <button disabled={act.busy} onClick={() => snooze(r, 7)}>Snooze a week</button>
                  </div>
                )}
              </div>
              {r.latest_note && (
                <p className="small"><span className="muted">Latest note ({r.latest_note.day}):</span> {r.latest_note.body}</p>
              )}
            </li>
          ))}
        </ul>
      </section>
    </main>
  )
}
