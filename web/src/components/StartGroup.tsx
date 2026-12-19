import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import { fmtUtcDay } from '../prefs.ts'
import type { Chat, ContactDetail } from '../types.ts'
import { useAction } from '../useAction.ts'

/** GET /circles/{id}/group-chat */
export interface CircleGroupChat {
  circle: { id: number; name: string }
  people: { id: number; name: string; handle: string }[]
  link: string
  chats: Chat[]
  problems: string[]
}

/** A group chat with everyone in a circle. Carmen never makes the group itself: **Open in
 *  Messages** opens a new message with them filled in, you write the first one and send
 *  it, and then the chat can be added here. A chat you already have with exactly them is
 *  offered first. */
export default function StartGroup({ circleId, onClose }: { circleId: number; onClose: () => void }) {
  const [data, setData] = useState<CircleGroupChat | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [opened, setOpened] = useState(false)
  const [checking, setChecking] = useState(false)
  const act = useAction()
  const navigate = useNavigate()

  const load = useCallback(async () => {
    setChecking(true)
    try {
      setData(await get<CircleGroupChat>(`/circles/${circleId}/group-chat`)); setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not look for their group chat')
    } finally {
      setChecking(false)
    }
  }, [circleId])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  async function add(chat: Chat) {
    const name = chat.named ? chat.name : data!.circle.name
    const made = await act.run(() => post<ContactDetail>('/contacts', { name, handle: chat.id, kind: 'group' }))
    if (made) navigate(`/contacts/${made.id}`)
  }

  const names = data ? data.people.map((p) => p.name.split(' ')[0]).join(', ') : ''

  return (
    <div className="stack cg-circle-message" role="region" aria-label="Group chat">
      <div className="section-head">
        <strong className="small">A group chat with {data?.circle.name ?? 'them'}</strong>
        <button type="button" className="link small" onClick={onClose}>Close</button>
      </div>
      {error && <p className="error small">{error}</p>}
      {!data && !error && <p className="muted small">Looking in Messages…</p>}
      {data && (
        <>
          {data.chats.length > 0 && (
            <div className="stack">
              <p className="small">You already have {data.chats.length === 1 ? 'a group' : 'groups'} with exactly them:</p>
              <ul className="plain stack">
                {data.chats.map((c) => (
                  <li key={c.id} className="small">
                    <strong>{c.name}</strong>
                    {c.last && <span className="muted"> · last {fmtUtcDay(c.last)}</span>}{' '}
                    {c.contact
                      ? <Link to={`/contacts/${c.contact.id}`}>Open {c.contact.name}</Link>
                      : <button type="button" className="link" disabled={act.busy} onClick={() => add(c)}>Add it to Carmen</button>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="small">{data.chats.length > 0 ? 'Or start a new one' : 'Start one'} with {names}: Messages
            opens with them filled in. Write the first message and send it there; that makes the group. Carmen
            doesn’t send anything.</p>
          <div className="filters">
            <a className="button-link primary-link" href={data.link} onClick={() => setOpened(true)}>Open in Messages</a>
            <button type="button" disabled={checking} onClick={() => void load()}>
              {checking ? 'Checking…' : 'Check again'}</button>
          </div>
          {opened && data.chats.every((c) => c.contact) && (
            <p className="muted small">Sent it? <strong>Check again</strong> to find the new group and add it here.</p>
          )}
          {data.problems.map((p) => <p key={p} className="muted small">{p}</p>)}
          {act.error && <p className="error small">{act.error}</p>}
        </>
      )}
    </div>
  )
}
