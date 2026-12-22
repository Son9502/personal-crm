import { useState } from 'react'
import { Link } from 'react-router'
import { post } from '../api.ts'
import { useSendStatus } from '../status.ts'
import { useAction } from '../useAction.ts'
import { wordDiff } from '../wordDiff.ts'

export type ImproveMode = 'fix' | 'versions' | 'shorter' | 'warmer' | 'personal'

/** POST /outbox/{id}/improve or /improve */
export interface ImproveResult {
  mode: ImproveMode
  model: string
  suggestions: { text: string; used: { key: string; label: string }[] }[]
  unchanged: boolean
  /** How many of your sent messages it was shown (Match my style) */
  style?: number
}

const MODES: { mode: ImproveMode; label: string; title: string }[] = [
  { mode: 'fix', label: 'Fix typos', title: 'Spelling and grammar only; your words and style stay' },
  { mode: 'versions', label: '3 versions', title: 'Three ways to say the same thing' },
  { mode: 'shorter', label: 'Shorter', title: 'The same, in fewer words' },
  { mode: 'warmer', label: 'Warmer', title: 'A little more personal' },
  { mode: 'personal', label: 'Personalize', title: 'Adds one thing Carmen knows about them (family, how you met…), and says which' },
]

/** Suggestions from the local model (Ollama) for a message: an unsent one (outboxId) or one
 *  you're writing (contactId). Nothing changes until you press Use this. */
export default function Improve({ text, outboxId, contactId, onUse, onClose }: {
  text: string
  outboxId?: number
  contactId?: number
  /** Put it in place; false: it didn't work, so the suggestions stay. */
  onUse: (text: string) => Promise<boolean> | void
  onClose: () => void
}) {
  const { llm, demo } = useSendStatus()
  const act = useAction()
  const [result, setResult] = useState<ImproveResult | null>(null)
  const [asked, setAsked] = useState<{ mode: ImproveMode; text: string } | null>(null)

  async function ask(mode: ImproveMode) {
    setResult(null)
    setAsked({ mode, text })
    const r = await act.run(() => outboxId !== undefined
      ? post<ImproveResult>(`/outbox/${outboxId}/improve`, { mode })
      : post<ImproveResult>('/improve', { mode, text, contact_id: contactId }))
    if (r) setResult(r)
  }

  async function use(s: string) {
    if ((await onUse(s)) !== false) onClose()
  }

  if (!llm) {
    return (
      <div className="improve stack" role="region" aria-label="Improve">
        <p className="muted small">{demo ? 'The demo has no Ollama, so Improve is off here.'
          : <>Improve uses Ollama on this Mac, and it isn’t set up. <Link to="/help?section=improve">How to set it up</Link></>}
          {' '}<button type="button" className="link small" onClick={onClose}>Close</button></p>
      </div>
    )
  }

  const stale = asked !== null && asked.text !== text
  return (
    <div className="improve stack" role="region" aria-label="Improve">
      <div className="filters">
        {MODES.map((m) => (
          <button key={m.mode} type="button" title={m.title} disabled={act.busy || !text.trim()}
            className={asked?.mode === m.mode ? 'on' : ''} onClick={() => void ask(m.mode)}>{m.label}</button>
        ))}
        <button type="button" className="link small" onClick={onClose}>Close</button>
      </div>
      {act.busy && <p className="muted small">Asking the model on this Mac… (a few seconds)</p>}
      {act.error && <p className="error small">{act.error}</p>}
      {result && !stale && (
        <div className="stack">
          {result.unchanged && <p className="small">No typos found.</p>}
          {!result.unchanged && result.suggestions.length === 0 && (
            <p className="muted small">Nothing worth showing this time (it changed too much or dropped their name): try again.</p>
          )}
          {result.suggestions.map((s, i) => (
            <div key={i} className="improve-suggestion stack">
              {result.mode === 'fix' ? (
                <p className="body" aria-label="Suggested fix">
                  {wordDiff(asked!.text, s.text).map((p, k) => p.op === 'same' ? <span key={k}>{p.text}</span>
                    : p.op === 'add' ? <ins key={k}>{p.text}</ins> : <del key={k}>{p.text}</del>)}
                </p>
              ) : <p className="body">{s.text}</p>}
              {s.used.length > 0 && <p className="muted small">Used: {s.used.map((u) => u.label).join(', ')}</p>}
              <div className="actions">
                <button type="button" className="primary" onClick={() => void use(s.text)}>Use this</button>
                {result.mode === 'fix' && <button type="button" onClick={onClose}>Keep mine</button>}
              </div>
            </div>
          ))}
          <p className="muted small">From {result.model}, on this Mac{result.style
            ? `, matching your style from ${result.style} of your sent message${result.style === 1 ? '' : 's'}` : ''}.
            Read it before you use it: small models get things wrong.</p>
        </div>
      )}
    </div>
  )
}
