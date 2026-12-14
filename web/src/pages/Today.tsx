import DatePhrase from '../components/DatePhrase.tsx'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get, patch, post } from '../api.ts'
import Avatar from '../components/Avatar.tsx'
import { ReminderList } from '../components/RemindersSection.tsx'
import { usePhotoIds } from '../photoIds.ts'
import { friendlyDay } from '../dates.ts'
import type { Reminder, TodayOccasion, TodayOverview } from '../types.ts'
import { useAction } from '../useAction.ts'

const KIND_ICON: Record<string, string> = { birthday: '🎂', anniversary: '💍', occasion: '📅', holiday: '🎉' }

/** The page the app opens on: what's on today (and what's happening about each), what
 *  needs you, and the coming week. Each part links to its full page. */
export default function Today() {
  const [data, setData] = useState<TodayOverview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const act = useAction()
  const photoIds = usePhotoIds()

  const load = useCallback(async () => {
    try {
      setData(await get<TodayOverview>('/today')); setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load')
    }
  }, [])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const changed = (m: string) => { setFlash(m); void load() }

  async function called(o: TodayOccasion) {
    if (await act.run(() => post(`/contacts/${o.contact_id}/touches`, { kind: 'call' }))) {
      changed(`${o.name}: logged a call today.`)
    }
  }

  async function setDone(r: Reminder, done: boolean) {
    if (await act.run(() => patch(`/reminders/${r.id}`, { done }))) changed(done ? 'Done.' : 'Opened again.')
  }

  if (error) return <main className="page"><h1>Today</h1><p className="error">{error}</p></main>
  if (!data) return <main className="page"><h1>Today</h1><p className="muted">Loading…</p></main>

  const needs = [
    { n: data.drafts_waiting, label: 'draft', to: '/drafts' },
    { n: data.whatsapp_due, label: 'to send on WhatsApp', to: '/drafts?tab=whatsapp', plural: false },
    { n: data.reminders.length, label: 'reminder', to: '/reach-out' },
    { n: data.reach_out_total, label: 'to reach out to', to: '/reach-out', plural: false },
  ]

  return (
    <main className="page">
      <h1>Today <span className="muted small">{friendlyDay(data.day)}</span></h1>
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      <section className="card stack section-gap">
        <h2>On today</h2>
        {data.occasions.length === 0 && <p className="muted">No birthdays, anniversaries or holidays today.</p>}
        {data.occasions.length > 0 && (
          <ul className="plain stack">
            {data.occasions.map((o) => (
              <li key={o.holiday_id ? `h${o.holiday_id}` : `${o.kind}-${o.contact_id}-${o.name}-${o.title}`}
                className="section-head">
                <div className="with-face">
                  {o.kind !== 'holiday' && o.contact_id
                    ? <Avatar id={o.contact_id} name={o.name ?? ''} photoId={photoIds.get(o.contact_id)} size={36} />
                    : <span className="face-icon" aria-hidden="true">{KIND_ICON[o.kind]}</span>}
                <div>
                  {o.kind !== 'holiday' && <span aria-hidden="true">{KIND_ICON[o.kind]} </span>}
                  {o.kind === 'holiday'
                    ? <Link to={`/holidays/${o.holiday_id}`}><strong>{o.title}</strong></Link>
                    : <><Link to={`/contacts/${o.contact_id}`}><strong>{o.name}</strong></Link> · {o.title}</>}
                  {o.detail && <span className="muted"> ({o.detail})</span>}
                  <div className="small">
                    <span className={o.act ? 'warn-text' : 'muted'}>{o.plan_text}</span>
                  </div>
                </div>
                </div>
                <div className="actions small">
                  {o.plan === 'waiting' && <Link to="/drafts">Review draft</Link>}
                  {o.act && o.kind !== 'holiday' && !o.relative && o.plan !== 'waiting' && (
                    <button disabled={act.busy} onClick={() => called(o)}>Called</button>
                  )}
                  {o.kind === 'holiday' && o.act && <Link to="/drafts">Review drafts</Link>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card stack section-gap">
        <h2>Needs you</h2>
        {needs.every((x) => x.n === 0) && <p className="muted">All caught up.</p>}
        <ul className="plain stack">
          {needs.filter((x) => x.n > 0).map((x) => (
            <li key={x.label}>
              <Link to={x.to}><strong>{x.n}</strong> {x.label}{x.plural !== false && x.n !== 1 ? 's' : ''}</Link>
            </li>
          ))}
        </ul>
        {data.reminders.length > 0 && (
          <ReminderList rows={data.reminders} busy={act.busy} onDone={setDone} showName />
        )}
        {data.reach_out.length > 0 && (
          <>
            <h3 className="small muted">Longest since you were in touch</h3>
            <ul className="plain stack">
              {data.reach_out.map((r) => (
                <li key={r.id} className="with-face">
                  <Avatar id={r.id} name={r.name} photoId={photoIds.get(r.id)} size={28} />
                  <span><Link to={`/contacts/${r.id}`}>{r.name}</Link> <span className="muted small">{r.summary}</span></span>
                </li>
              ))}
            </ul>
            {data.reach_out_total > data.reach_out.length && (
              <p className="small"><Link to="/reach-out">All {data.reach_out_total} on Reach out</Link></p>
            )}
          </>
        )}
      </section>

      <section className="card stack section-gap">
        <div className="section-head">
          <h2>Coming up this week</h2>
          <Link className="small" to="/calendar">Calendar</Link>
        </div>
        {data.coming_up.length === 0 && <p className="muted">Nothing in the next 7 days.</p>}
        {data.coming_up.length > 0 && (
          <ul className="plain timeline">
            {data.coming_up.map((e) => (
              <li key={`${e.day}-${e.kind}-${e.holiday_id ?? ''}-${e.contact_id ?? ''}-${e.name ?? ''}-${e.title}`}>
                <span className="muted small timeline-day">{friendlyDay(e.day)}</span>
                <span className="grow">
                  {e.contact_id && e.kind !== 'holiday' && <><Avatar id={e.contact_id} name={e.name ?? ''}
                    photoId={photoIds.get(e.contact_id)} size={22} />{' '}</>}
                  <span aria-hidden="true">{KIND_ICON[e.kind] ?? '📅'} </span>
                  {e.kind === 'holiday'
                    ? <><Link to={`/holidays/${e.holiday_id}`}>{e.title}</Link>
                      <span className="muted small"> · {e.people} {e.people === 1 ? 'person' : 'people'}</span></>
                    : (e.kind === 'birthday' || e.kind === 'anniversary') && !e.relation_id
                      ? <DatePhrase e={e} what={e.kind} />
                      : <>{e.contact_id ? <Link to={`/contacts/${e.contact_id}`}>{e.name}</Link> : e.name} · {e.title}</>}
                  {e.detail && <span className="muted small"> ({e.detail})</span>}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  )
}
