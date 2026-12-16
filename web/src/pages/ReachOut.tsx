import { useCallback, useContext, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, get, patch, post } from '../api.ts'
import Avatar from '../components/Avatar.tsx'
import RecentNotes from '../components/RecentNotes.tsx'
import { ReminderList } from '../components/RemindersSection.tsx'
import { daysFromToday, gapText, sentence, whenText } from '../format.ts'
import type { Contact, DueRow, Reminder, Tag } from '../types.ts'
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
  const [noRhythm, setNoRhythm] = useState<number | null>(null)
  const [everyone, setEveryone] = useState(false)
  const [params] = useSearchParams()
  const [tag, setTag] = useState(() => params.get('tag') ?? '')   // ?tag=: from a tag's page
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const act = useAction()

  const load = useCallback(async () => {
    try {
      const q = new URLSearchParams({ all: String(everyone) })
      if (tag) q.set('tag', tag)
      const [d, r, t, all, cs] = await Promise.all([get<DueRow[]>(`/due?${q}`), get<Reminder[]>('/reminders'),
        get<Tag[]>('/tags'), get<DueRow[]>('/due?all=true'), get<Contact[]>('/contacts')])
      const on = new Set(all.map((x) => x.id))
      setDue(d); setFollow(r); setTagList(t); setError(null)
      setNoRhythm(cs.filter((c) => c.kind === 'person' && !c.is_me && !on.has(c.id)).length)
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

  const dueCount = (due ?? []).filter((r) => r.due).length

  return (
    <main className="page page-wide">
      <div className="page-head">
        <div>
          <h1>Reach out</h1>
          <p className="muted">{due === null ? '\u00a0' : dueCount === 0 ? 'Nobody’s past their usual gap.'
            : `${dueCount} ${dueCount === 1 ? 'person' : 'people'} past how often you want to talk, most overdue first`}</p>
        </div>
        <div className="filters">
          <div className="field">
            <label htmlFor="due-tag">Tag</label>
            <select id="due-tag" value={tag} onChange={(e) => setTag(e.target.value)}>
              <option value="">Everyone</option>
              {tagList.map((t) => <option key={t.id} value={t.name}>{t.name}</option>)}
            </select>
          </div>
          <label className="check"><input type="checkbox" checked={everyone}
            onChange={(e) => setEveryone(e.target.checked)} />Also who isn’t due yet</label>
        </div>
      </div>
      {reachOutOff && (
        <p className="note">Reach-out reminders are off for everyone (<Link to="/settings?section=reach-out">Settings</Link>). Your own
          follow-up reminders still work.</p>
      )}
      {error && <p className="error">{error}</p>}
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      <div className="two-col reach-layout">
        <section className="stack">
          {withInterval.length === 0 && (
            <p className="note small">No tag has an interval yet. Set one on a tag’s page (e.g. close
              friends every month), or on a person’s page.</p>
          )}
          {due && due.length === 0 && <p className="muted empty">{everyone ? 'Nobody has an interval or a usual rhythm yet.' : 'Nobody’s due.'}</p>}
          <Pager paged={paged} noun="people" />
          {paged.rows.length > 0 && (
            <ul className="plain card reach-list">
              {paged.rows.map((r) => <DueItem key={r.id} r={r} busy={act.busy} onTouched={touched} onSnooze={snooze} />)}
              <li className="muted small reach-foot">The line marks how often you want to talk (or their usual gap);
                the bar is how long it’s been. A message either way, or a call or catch-up you log, counts.</li>
            </ul>
          )}
        </section>

        <aside className="stack">
          <section className="card stack">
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
          {noRhythm !== null && noRhythm > 0 && (
            <section className="card stack">
              <h2>Not on a rhythm</h2>
              <p className="small muted">{noRhythm} {noRhythm === 1 ? 'person has' : 'people have'} no interval and no
                usual gap yet. <Link to="/tags">Set one on a tag</Link>, or pick people on <Link to="/contacts">Contacts</Link>.</p>
            </section>
          )}
          <RecentNotes />
        </aside>
      </div>
    </main>
  )
}

const SCALE = 3   // the bar runs to three times their gap; the line sits at one

/** One person: who, their gap and how long it's been (as a bar against a line), and what to do. */
function DueItem({ r, busy, onTouched, onSnooze }: {
  r: DueRow; busy: boolean; onTouched: (r: DueRow, k: 'call' | 'in-person') => void; onSnooze: (r: DueRow, d: number) => void
}) {
  const since = r.days_since
  // The gap that matters: when they're due, the one they're past (their interval, else their usual gap).
  const byEvery = r.every_days !== null && (!r.due || r.usual_gap === null || since === null || since >= r.every_days)
  const gap = byEvery ? r.every_days : r.usual_gap
  const width = gap && since !== null ? Math.min(100, (since / gap / SCALE) * 100) : r.never_in_touch ? 100 : 0
  const gapWord = gap ? `${byEvery ? 'every' : 'usually every'} ${gapText(gap)}` : null
  const extra = [
    !r.due && r.snoozed_until ? `Snoozed until ${fmtDay(r.snoozed_until)}` : null,
    !r.due && !r.snoozed_until && r.due_in !== null ? `Due ${whenText(r.due_in)}` : null,
    r.who_starts,
    r.open_reminders > 0 ? `${r.open_reminders} reminder${r.open_reminders === 1 ? '' : 's'}` : null,
  ].filter(Boolean)
  const sinceWord = r.never_in_touch ? 'never in touch' : since === null ? null : since === 0 ? 'today' : `${gapText(since)} ago`
  return (
    <li className={`reach-item${r.due ? '' : ' quiet'}`}>
      <Avatar id={r.id} name={r.name} photoId={r.photo_id} kind={r.kind} size={40} />
      <div className="reach-main">
        <div className="reach-top">
          <span>
            <Link to={`/contacts/${r.id}`}><strong>{r.name}</strong></Link>
            {r.kind === 'group' && <span className="badge">group</span>}
          </span>
          <span className="small muted">{gapWord}{gapWord && sinceWord ? ' · ' : ''}
            {sinceWord && <strong className={r.due ? 'warn-text' : ''}>{sinceWord}</strong>}</span>
        </div>
        {gap && (
          <div className={`reach-bar${r.due ? ' due' : ''}`} role="img"
            aria-label={`${sinceWord ?? 'No messages yet'}, against ${gapWord}`}>
            <div className="reach-fill" style={{ width: `${width}%` }} />
            <div className="reach-mark" style={{ left: `${100 / SCALE}%` }} />
          </div>
        )}
        {r.holiday_only && <div className="small">{sentence(r.holiday_only)}. Worth a message in between.</div>}
        {extra.length > 0 && <div className="small muted">{extra.join(' · ')}</div>}
        {r.latest_note && <p className="small reach-note"><span className="muted">Latest note ({r.latest_note.day}):</span> {r.latest_note.body}</p>}
      </div>
      {r.due && (
        <div className="actions small reach-actions">
          <Link className="button-link primary-link" to={`/contacts/${r.id}#compose`}>Write</Link>
          <button disabled={busy} onClick={() => onTouched(r, 'call')}>Called</button>
          <button disabled={busy} onClick={() => onTouched(r, 'in-person')}>Saw them</button>
          <button disabled={busy} onClick={() => onSnooze(r, 7)}>Snooze a week</button>
        </div>
      )}
    </li>
  )
}
