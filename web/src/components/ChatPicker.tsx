import { useEffect, useMemo, useState } from 'react'
import { ApiError, get } from '../api.ts'
import type { Chat } from '../types.ts'

/** Search your Messages group chats and pick one; no copying ids by hand. */
export default function ChatPicker({ selected, onPick }: {
  selected: string; onPick: (chat: Chat) => void
}) {
  const [chats, setChats] = useState<Chat[] | null>(null)
  const [problems, setProblems] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')

  useEffect(() => {
    get<{ chats: Chat[]; problems: string[] }>('/chats')
      .then((r) => { setChats(r.chats); setProblems(r.problems) })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not list your chats'))
  }, [])

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (chats ?? []).filter((c) => !needle || c.name.toLowerCase().includes(needle) ||
      c.id.toLowerCase().includes(needle) || c.members.some((m) => m.toLowerCase().includes(needle)))
  }, [chats, q])

  return (
    <div className="stack chat-picker">
      <div className="field">
        <label htmlFor="chat-search">Find the group chat (name, someone in it, or a number)</label>
        <input id="chat-search" type="search" value={q} onChange={(e) => setQ(e.target.value)}
          placeholder="family" />
      </div>
      {error && <p className="error">{error}</p>}
      {problems.map((p) => <p key={p} className="note small">{p}</p>)}
      {chats === null && !error && <p className="muted small">Asking Messages…</p>}
      {chats && shown.length === 0 && <p className="muted small">No group chats match.</p>}
      <ul className="plain chat-list" role="listbox" aria-label="Group chats">
        {shown.slice(0, 50).map((c) => (
          <li key={c.id}>
            <button type="button" role="option" aria-selected={c.id === selected}
              className={c.id === selected ? 'chat-option picked' : 'chat-option'}
              disabled={!!c.contact} onClick={() => onPick(c)}>
              <span className="chat-name">{c.name}{!c.named && <span className="muted"> (unnamed)</span>}</span>
              <span className="muted small">
                {c.contact ? `already contact: ${c.contact.name}`
                  : [c.members.length ? `${c.members.length} ${c.members.length === 1 ? 'person' : 'people'}` : '',
                    c.last ? `last ${c.last.slice(0, 10)}` : ''].filter(Boolean).join(' · ')}
              </span>
              {c.named && c.members.length > 0 && !c.contact && (
                <span className="muted small chat-members">
                  {c.members.slice(0, 5).join(', ')}{c.members.length > 5 ? ' …' : ''}
                </span>
              )}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
