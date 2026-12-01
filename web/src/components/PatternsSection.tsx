import { Fragment, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get } from '../api.ts'
import { useSendStatus } from '../status.ts'
import type { GroupMember, Patterns, PatternsResponse } from '../types.ts'
import MiniColumns from './MiniColumns.tsx'

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const HOURS = Array.from({ length: 24 }, (_, h) => (h === 0 ? '12am' : h < 12 ? `${h}am` : h === 12 ? '12pm' : `${h - 12}pm`))
const KIND_NAMES: Record<string, string> = {
  text: 'Texts', photo: 'Photos', video: 'Videos', voice: 'Voice notes', link: 'Links',
  reaction: 'Reactions', sticker: 'Stickers', app: 'App messages', file: 'Files',
}

function duration(minutes: number | null): string {
  if (minutes === null) return '–'
  if (minutes < 1) return 'under a minute'
  if (minutes < 60) return `about ${Math.round(minutes)} min`
  const h = minutes / 60
  if (h < 24) return h >= 1.5 ? `about ${Math.round(h)} h` : 'about an hour'
  return `about ${Math.round(h / 24)} day(s)`
}

/** Who starts conversations, reply speed, when you talk, kinds of messages and balance,
 *  from Messages metadata (never text). */
export default function PatternsSection({ contactId, firstName }: { contactId: number; firstName: string }) {
  const { llm } = useSendStatus()
  const [data, setData] = useState<PatternsResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [asTable, setAsTable] = useState(false)
  const [ai, setAi] = useState<string | null>(null)
  const [aiBusy, setAiBusy] = useState(false)

  useEffect(() => {
    get<PatternsResponse>(`/contacts/${contactId}/patterns`).then(setData)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load patterns'))
  }, [contactId])

  async function describe() {
    setAiBusy(true)
    try {
      const r = await get<PatternsResponse>(`/contacts/${contactId}/patterns?ai=true`)
      setAi(r.ai_summary ?? 'Ollama didn’t answer: is it running?')
    } catch {
      setAi('Ollama didn’t answer: is it running?')
    } finally {
      setAiBusy(false)
    }
  }

  if (error) return <section className="card"><p className="error">{error}</p></section>
  if (!data) return <section className="card"><p className="muted">Loading…</p></section>
  const p = data.patterns
  const them = p?.group ? 'Them' : firstName
  const totalStarts = p ? p.starts.you + p.starts.them : 0
  const youPct = totalStarts ? Math.round((100 * (p?.starts.you ?? 0)) / totalStarts) : 0
  const kinds = p ? Object.entries(p.kinds).filter(([, v]) => v.sent || v.received)
    .sort((a, b) => (b[1].sent + b[1].received) - (a[1].sent + a[1].received)) : []

  return (
    <>
    {p?.group && <MembersSection p={p} members={data.members} />}
    <section className="card stack">
      <div className="section-head">
        <h2>Conversation patterns</h2>
        {p && <button className="link small" onClick={() => setAsTable((v) => !v)}>
          {asTable ? 'Show charts' : 'Show as table'}</button>}
      </div>
      <p>{data.summary}</p>
      {p && llm && (
        <div className="actions small">
          <button disabled={aiBusy} onClick={describe}>{aiBusy ? 'Asking Ollama…' : 'Describe with Ollama'}</button>
          <span className="muted">Uses only these numbers and their first name, on this Mac.</span>
        </div>
      )}
      {ai && <p className="note">{ai}</p>}
      {!p && <p className="muted small">Patterns come from your Messages history: run <code>crm sync-stats</code>.</p>}

      {p && !asTable && (
        <div className="patterns-grid">
          <div className="stack">
            <h3 className="small muted">Who starts conversations ({totalStarts})</h3>
            {totalStarts > 0 && (
              <div className="viz-root">
                <div className="split" role="img" aria-label={`You started ${p.starts.you}, ${them} ${p.starts.them}`}>
                  {p.starts.you > 0 && <span className="s1" style={{ width: `${youPct}%` }} />}
                  {p.starts.them > 0 && <span className="s2" style={{ width: `${100 - youPct}%` }} />}
                </div>
                <ul className="legend small">
                  <li><span className="swatch s1" />You {p.starts.you} ({youPct}%)</li>
                  <li><span className="swatch s2" />{them} {p.starts.them} ({100 - youPct}%)</li>
                </ul>
              </div>
            )}
            {!p.group && (
              <>
                <h3 className="small muted">Typical reply</h3>
                <p className="small">{firstName}: <strong>{duration(p.reply_minutes.them)}</strong>
                  {' · '}you: <strong>{duration(p.reply_minutes.you)}</strong></p>
              </>
            )}
            <h3 className="small muted">Messages (last year)</h3>
            <p className="small">Sent <strong>{p.sent}</strong> · received <strong>{p.received}</strong></p>
          </div>
          <div className="stack">
            <h3 className="small muted">By time of day</h3>
            <MiniColumns values={p.hours} labels={HOURS} every={6} label="Messages by hour" />
            <h3 className="small muted">By weekday{data.weekend_share !== null && ` (${data.weekend_share}% at weekends)`}</h3>
            <MiniColumns values={p.weekdays} labels={WEEKDAYS} label="Messages by weekday" />
          </div>
          <div className="stack">
            <h3 className="small muted">Kinds of messages</h3>
            <KindsTable kinds={kinds} />
          </div>
        </div>
      )}

      {p && asTable && (
        <div className="stack">
          <table className="data-table small">
            <tbody>
              <tr><td>Started by you</td><td className="num">{p.starts.you}</td></tr>
              <tr><td>Started by {them}</td><td className="num">{p.starts.them}</td></tr>
              {!p.group && <tr><td>{firstName}&rsquo;s typical reply</td><td className="num">{duration(p.reply_minutes.them)}</td></tr>}
              {!p.group && <tr><td>Your typical reply</td><td className="num">{duration(p.reply_minutes.you)}</td></tr>}
              <tr><td>Sent / received</td><td className="num">{p.sent} / {p.received}</td></tr>
            </tbody>
          </table>
          {/* Two halves of the day, one under the other, so all 24 hours fit the page width. */}
          <table className="data-table small hours-table">
            <caption className="muted small">Messages by hour</caption>
            <tbody>
              {[0, 12].map((start) => (
                <Fragment key={start}>
                  <tr className={start ? 'half-start' : undefined}>
                    <th scope="row">Hour</th>
                    {HOURS.slice(start, start + 12).map((h) => <th key={h} scope="col" className="num">{h}</th>)}
                  </tr>
                  <tr>
                    <th scope="row">Messages</th>
                    {p.hours.slice(start, start + 12).map((v, i) => <td key={HOURS[start + i]} className="num">{v}</td>)}
                  </tr>
                </Fragment>
              ))}
            </tbody>
          </table>
          <table className="data-table small">
            <thead><tr><th>Day</th>{WEEKDAYS.map((d) => <th key={d} className="num">{d}</th>)}</tr></thead>
            <tbody><tr><td>Messages</td>{p.weekdays.map((v, i) => <td key={WEEKDAYS[i]} className="num">{v}</td>)}</tr></tbody>
          </table>
          <KindsTable kinds={kinds} />
        </div>
      )}
      {p && <p className="muted small">Counts only, never message text. Since {p.since}; a conversation starts after 12 hours of quiet.</p>}
    </section>
    </>
  )
}

/** Who's in a group chat, and who starts its conversations. Only this chat's messages:
 *  one-to-one chats with the same people count on their own pages. */
function MembersSection({ p, members }: { p: Patterns; members: GroupMember[] }) {
  const total = p.starts.you + p.starts.them
  const pct = (n: number) => (total ? Math.round((100 * n) / total) : 0)
  const current = members.filter((m) => m.current).length
  return (
    <section className="card stack">
      <h2>Members</h2>
      <p className="muted small">
        {current} {current === 1 ? 'person' : 'people'} besides you. Counts are from this chat only;
        one-to-one chats with them count on their own pages.
      </p>
      <div className="table-scroll viz-root">
        <table className="data-table small members-table">
          <thead>
            <tr><th>Member</th><th className="num">Started</th><th className="share">Share of starts</th>
              <th className="num">Messages</th></tr>
          </thead>
          <tbody>
            <tr>
              <td><span className="swatch s1" /> You</td>
              <td className="num">{p.starts.you}</td>
              <td className="share"><ShareBar value={pct(p.starts.you)} you /></td>
              <td className="num">{p.sent}</td>
            </tr>
            {members.map((m) => (
              <tr key={m.handle} className={m.current ? undefined : 'quiet'}>
                <td>
                  <span className="swatch s2" />{' '}
                  {m.contact ? <Link to={`/contacts/${m.contact.id}`}>{m.contact.name}</Link> : m.handle}
                  {m.contact && <span className="muted"> {m.handle}</span>}
                  {!m.current && <span className="muted"> (left)</span>}
                </td>
                <td className="num">{m.starts}</td>
                <td className="share"><ShareBar value={pct(m.starts)} /></td>
                <td className="num">{m.messages}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Overall</th>
              <td className="num">{total}</td>
              <td className="share muted">you {pct(p.starts.you)}% · others {total ? 100 - pct(p.starts.you) : 0}%</td>
              <td className="num">{p.sent + p.received}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  )
}

function ShareBar({ value, you = false }: { value: number; you?: boolean }) {
  return (
    <span className="share-bar" role="img" aria-label={`${value}%`}>
      <span className="share-track"><span className={you ? 's1' : 's2'} style={{ width: `${value}%` }} /></span>
      <span className="share-label">{value}%</span>
    </span>
  )
}

function KindsTable({ kinds }: { kinds: [string, { sent: number; received: number }][] }) {
  return (
    <table className="data-table small">
      <thead><tr><th>Kind</th><th className="num">Sent</th><th className="num">Received</th></tr></thead>
      <tbody>
        {kinds.map(([k, v]) => (
          <tr key={k}><td>{KIND_NAMES[k] ?? k}</td><td className="num">{v.sent}</td><td className="num">{v.received}</td></tr>
        ))}
      </tbody>
    </table>
  )
}
