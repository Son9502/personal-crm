import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router'
import { get } from '../api.ts'
import { NAV, OTHER_PAGES } from '../nav.ts'
import { usePhotoIds } from '../photoIds.ts'
import { useSendStatus } from '../status.ts'
import { looksLikeQuestion } from '../ask.ts'
import type { Contact } from '../types.ts'
import Avatar from './Avatar.tsx'

const SHOWN = 8
const PAGES = [...NAV.flatMap((g) => g.items), ...OTHER_PAGES]

type Hit =
  | { type: 'contact'; key: string; to: string; c: Contact }
  | { type: 'page'; key: string; to: string; label: string }
  | { type: 'ask'; key: string; to: string; label: string }

/** ⌘K (Ctrl K): type a name, nickname or page, arrow keys and Enter (or click) to go there. */
export default function FindPerson({ open, onClose }: { open: boolean; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement | null>(null)
  const [contacts, setContacts] = useState<Contact[] | null>(null)
  const [q, setQ] = useState('')
  const [hi, setHi] = useState(0)
  const photos = usePhotoIds()
  const navigate = useNavigate()
  const canAsk = Boolean(useSendStatus().ask)

  useEffect(() => {
    const d = dialog.current
    if (!d) return
    if (open && !d.open) {
      setQ(''); setHi(0)
      d.showModal()
      get<Contact[]>('/contacts').then(setContacts).catch(() => setContacts([]))
    } else if (!open && d.open) {
      d.close()
    }
  }, [open])

  const hits = useMemo<Hit[]>(() => {
    const needle = q.trim().toLowerCase()
    const people = (contacts ?? [])
      .filter((c) => !c.archived_at && (!needle || c.name.toLowerCase().includes(needle)
        || (c.nickname ?? '').toLowerCase().includes(needle)))
      // names that start with what you typed first, then the rest A to Z
      .sort((a, b) => Number(!a.name.toLowerCase().startsWith(needle)) - Number(!b.name.toLowerCase().startsWith(needle))
        || a.name.localeCompare(b.name))
      .slice(0, SHOWN)
      .map((c): Hit => ({ type: 'contact', key: `c${c.id}`, to: `/contacts/${c.id}`, c }))
    const pages = needle
      ? PAGES.filter((p) => p.label.toLowerCase().includes(needle))
        .map((p): Hit => ({ type: 'page', key: `p${p.to}`, to: p.to, label: p.label }))
      : []
    const typed = q.trim()
    const ask: Hit[] = canAsk && typed.length >= 3
      ? [{ type: 'ask', key: 'ask', to: `/ask?q=${encodeURIComponent(typed)}`, label: typed }] : []
    // A question goes first (Enter asks it); otherwise asking is the last choice.
    return looksLikeQuestion(typed) ? [...ask, ...people, ...pages] : [...people, ...pages, ...ask]
  }, [contacts, q, canAsk])

  function go(h: Hit) {
    onClose()
    navigate(h.to)
  }

  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      setHi((i) => Math.max(0, Math.min(hits.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1))))
    } else if (e.key === 'Enter' && hits[hi]) {
      e.preventDefault()
      go(hits[hi])
    }
  }

  return (
    <dialog ref={dialog} className="find" aria-label="Find someone" onClose={onClose}
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className="find-box">
        <input autoFocus value={q} placeholder={canAsk ? 'Find someone or a page, or ask a question' : 'Find someone, or a page'}
          aria-label="Find someone, or a page"
          role="combobox" aria-expanded="true" aria-controls="find-list" autoComplete="off"
          aria-activedescendant={hits[hi] ? `find-${hits[hi].key}` : undefined}
          onChange={(e) => { setQ(e.target.value); setHi(0) }} onKeyDown={onKey} />
        <ul id="find-list" role="listbox" className="find-list">
          {contacts === null && <li className="muted small">Loading…</li>}
          {contacts !== null && hits.length === 0 && <li className="muted small">Nobody matches “{q.trim()}”.</li>}
          {hits.map((h, i) => (
            <li key={h.key} id={`find-${h.key}`} role="option" aria-selected={i === hi} className={i === hi ? 'hi' : ''}
              onMouseEnter={() => setHi(i)} onMouseDown={(e) => { e.preventDefault(); go(h) }}>
              {h.type === 'contact' ? (
                <>
                  <Avatar id={h.c.id} name={h.c.name} photoId={photos.get(h.c.id)} kind={h.c.kind} size={28} />
                  <span className="grow">{h.c.name}{h.c.nickname && <span className="muted small"> ({h.c.nickname})</span>}</span>
                  {h.c.kind === 'group' && <span className="muted small">Group chat</span>}
                </>
              ) : h.type === 'ask' ? (
                <><span className="find-page-icon" aria-hidden="true">?</span><span className="grow">Ask Carmen: “{h.label}”</span><span className="muted small">Ask</span></>
              ) : (
                <><span className="find-page-icon" aria-hidden="true">→</span><span className="grow">{h.label}</span><span className="muted small">Page</span></>
              )}
            </li>
          ))}
        </ul>
        <p className="find-hint muted small">↑↓ to choose · Enter to open · Esc to close</p>
      </div>
    </dialog>
  )
}
