import { useEffect, useMemo, useState } from 'react'
import { ApiError, get } from '../api.ts'
import type { Chat } from '../types.ts'
import { fmtUtcDay } from '../prefs.ts'

/** Search your Messages group chats and pick one; no copying ids by hand. */
export default function ChatPicker({ selected, onPick }: {
  selected: string; onPick: (chat: Chat) => void
}) {
  const [chats, setChats] = useState<Chat[] | null>(null)
  const [problems, setProblems] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [months, setMonths] = useState(0)  // 0 = any time
  const [since, setSince] = useState('')   // YYYY-MM-DD: the first day of that period

  function pickMonths(n: number) {
    setMonths(n)
    if (!n) { setSince(''); return }
    const d = new Date()
    d.setDate(1)
    d.setMonth(d.getMonth() - (n - 1))  // 1 = this month
    setSince(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`)
  }

  useEffect(() => {
    get<{ chats: Chat[]; problems: string[] }>('/chats')
      .then((r) => { setChats(r.chats); setProblems(r.problems) })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not list your chats'))
  }, [])

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    // A number typed in any format ("(206) 555-0101") matches on its digits.
    const digits = needle.replace(/\D/g, '')
    const byNumber = digits.length >= 4 && !/[a-z@]/.test(needle)
    return (chats ?? []).filter((c) => {
      if (since && !(c.last && c.last.slice(0, 10) >= since)) return false
      if (!needle) return true
      if (byNumber) return c.handles.some((h) => h.replace(/\D/g, '').includes(digits))
      return c.name.toLowerCase().includes(needle) || c.id.toLowerCase().includes(needle) ||
        c.members.some((m) => m.toLowerCase().includes(needle)) ||
        c.handles.some((h) => h.toLowerCase().includes(needle))
    })
  }, [chats, q, since])

  return (
    <div className="stack chat-picker">
      <div className="filters">
        <div className="field grow">
          <label htmlFor="chat-search">Find the group chat (name, someone in it, or a number)</label>
          <input id="chat-search" type="search" value={q} onChange={(e) => setQ(e.target.value)}
            placeholder="family, Sam, or (206) 555-0101" />
        </div>
        <div className="field">
          <label htmlFor="chat-months">Active in</label>
          <select id="chat-months" value={months} onChange={(e) => pickMonths(Number(e.target.value))}>
            <option value={0}>Any time</option>
            <option value={1}>This month</option>
            <option value={3}>Last 3 months</option>
            <option value={6}>Last 6 months</option>
            <option value={12}>Last 12 months</option>
          </select>
        </div>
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
                    c.last ? `last ${fmtUtcDay(c.last)}` : ''].filter(Boolean).join(' · ')}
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
