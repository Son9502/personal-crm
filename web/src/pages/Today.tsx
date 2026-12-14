import DatePhrase from '../components/DatePhrase.tsx'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get, patch, post } from '../api.ts'
import Avatar from '../components/Avatar.tsx'
import DraftCard from '../components/DraftCard.tsx'
import { ReminderList } from '../components/RemindersSection.tsx'
import { usePhotoIds } from '../photoIds.ts'
import { friendlyDay } from '../dates.ts'
import type { OutboxItem, Reminder, TodayOccasion, TodayOverview } from '../types.ts'
import { useAction } from '../useAction.ts'

const KIND_ICON: Record<string, string> = { birthday: '🎂', anniversary: '💍', occasion: '📅', holiday: '🎉' }
/** Drafts shown on Today to approve there; the rest are a click away on Drafts. */
const DRAFTS_SHOWN = 3

/** The page the app opens on: how much is waiting (four counts), then what needs you
 *  (the next drafts to approve, reminders due) beside what's on today, the coming week and
 *  who it's been longest since. Each part links to its full page. */
export default function Today() {
  const [data, setData] = useState<TodayOverview | null>(null)
  const [drafts, setDrafts] = useState<OutboxItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const act = useAction()
  const photoIds = usePhotoIds()

  const load = useCallback(async () => {
    try {
      const [today, outbox] = await Promise.all([get<TodayOverview>('/today'), get<OutboxItem[]>('/outbox')])
      setData(today); setDrafts(outbox.filter((x) => x.status === 'draft')); setError(null)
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

  const tiles = [
    { n: data.drafts_waiting, label: data.drafts_waiting === 1 ? 'draft to review' : 'drafts to review', to: '/drafts',
      sub: data.whatsapp_due ? `and ${data.whatsapp_due} to send on WhatsApp` : null },
    { n: data.reminders.length, label: data.reminders.length === 1 ? 'reminder due' : 'reminders due', to: '/reach-out' },
    { n: data.reach_out_total, label: 'to reach out to', to: '/reach-out' },
    { n: data.coming_up.length, label: data.coming_up.length === 1 ? 'date this week' : 'dates this week', to: '/calendar' },
  ]
  const nothingNeeded = drafts.length === 0 && data.reminders.length === 0 && data.whatsapp_due === 0

  return (
    <main className="page wide">
      <header className="today-head">
        <p className="muted small">{friendlyDay(data.day)}</p>
        <h1>Today</h1>
      </header>
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      <nav className="tiles" aria-label="What's waiting">
        {tiles.map((t) => (
          <Link key={t.label} to={t.to} className={`tile${t.n ? '' : ' zero'}`}>
            <span className="tile-n">{t.n}</span>
            <span className="tile-label">{t.label}</span>
            {t.sub && <span className="tile-sub">{t.sub}</span>}
          </Link>
        ))}
      </nav>

      <div className="two-col">
        <section className="stack col-main" aria-labelledby="needs-you">
          <div className="section-head">
            <h2 id="needs-you">Needs you</h2>
            {drafts.length > DRAFTS_SHOWN && <Link className="small" to="/drafts">All {drafts.length} drafts</Link>}
          </div>
          {nothingNeeded && <p className="card muted">All caught up.</p>}
          {data.whatsapp_due > 0 && (
            <p className="card small"><Link to="/drafts?tab=whatsapp"><strong>{data.whatsapp_due}</strong> to send on
              WhatsApp</Link> <span className="muted">(you press send)</span></p>
          )}
          {drafts.slice(0, DRAFTS_SHOWN).map((x) => (
            <DraftCard key={`${x.id}-${x.status}-${x.body}`} item={x}
              onChanged={(m) => changed(m ?? `${x.name}: done.`)} />
          ))}
          {data.reminders.length > 0 && (
            <section className="card stack">
              <h3 className="card-title">Reminders</h3>
              <ReminderList rows={data.reminders} busy={act.busy} onDone={setDone} showName />
            </section>
          )}
        </section>

        <aside className="stack col-side">
          <section className="card stack">
            <h2 className="card-title">On today</h2>
            {data.occasions.length === 0 && <p className="muted small">No birthdays, anniversaries or holidays today.</p>}
            {data.occasions.length > 0 && (
              <ul className="plain stack">
                {data.occasions.map((o) => (
                  <li key={o.holiday_id ? `h${o.holiday_id}` : `${o.kind}-${o.contact_id}-${o.name}-${o.title}`}
                    className="with-face top">
                    {o.kind !== 'holiday' && o.contact_id
                      ? <Avatar id={o.contact_id} name={o.name ?? ''} photoId={photoIds.get(o.contact_id)} size={32} />
                      : <span className="face-icon" aria-hidden="true">{KIND_ICON[o.kind]}</span>}
                    <div className="grow-text">
                      {o.kind === 'holiday'
                        ? <Link to={`/holidays/${o.holiday_id}`}><strong>{o.title}</strong></Link>
                        : <><Link to={`/contacts/${o.contact_id}`}><strong>{o.name}</strong></Link> · {o.title}</>}
                      {o.detail && <span className="muted"> ({o.detail})</span>}
                      <div className="small">
                        <span className={o.act ? 'warn-text' : 'muted'}>{o.plan_text}</span>
                      </div>
                      <div className="actions small">
                        {o.plan === 'waiting' && <Link to="/drafts">Review draft</Link>}
                        {o.act && o.kind !== 'holiday' && !o.relative && o.plan !== 'waiting' && (
                          <button disabled={act.busy} onClick={() => called(o)}>Called</button>
                        )}
                        {o.kind === 'holiday' && o.act && <Link to="/drafts">Review drafts</Link>}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card stack">
            <div className="section-head">
              <h2 className="card-title">This week</h2>
              <Link className="small" to="/calendar">Calendar</Link>
            </div>
            {data.coming_up.length === 0 && <p className="muted small">Nothing in the next 7 days.</p>}
            {data.coming_up.length > 0 && (
              <ul className="plain week-list">
                {data.coming_up.map((e) => (
                  <li key={`${e.day}-${e.kind}-${e.holiday_id ?? ''}-${e.contact_id ?? ''}-${e.name ?? ''}-${e.title}`}>
                    <span className="muted small week-day">{friendlyDay(e.day)}</span>
                    <span>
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

          {data.reach_out.length > 0 && (
            <section className="card stack">
              <h2 className="card-title">Longest since in touch</h2>
              <ul className="plain stack">
                {data.reach_out.map((r) => (
                  <li key={r.id} className="with-face top">
                    <Avatar id={r.id} name={r.name} photoId={photoIds.get(r.id)} size={28} />
                    <span className="grow-text"><Link to={`/contacts/${r.id}`}>{r.name}</Link>
                      <span className="muted small block">{r.summary}</span></span>
                  </li>
                ))}
              </ul>
              <p className="small"><Link to="/reach-out">All {data.reach_out_total} on Reach out</Link></p>
            </section>
          )}
        </aside>
      </div>
    </main>
  )
}
