import { useState } from 'react'
import { ApiError, patch, post } from '../api.ts'
import { daysFromToday, friendlyDay } from '../dates.ts'
import type { OutboxItem } from '../types.ts'
import SendNowButton from './SendNowButton.tsx'
import { fmtClock, fmtDateTime, fmtDay } from '../prefs.ts'

const SOURCE_HELP: Record<string, string> = {
  personal: 'written for this person',
  tag: 'written for one of their tags',
  pool: 'picked from the holiday pool',
  default: 'default template',
}

interface Props {
  item: OutboxItem
  /** Called after any change, with a message worth showing (e.g. the send result). */
  onChanged: (message?: string) => void
  showName?: boolean
}

/** "Dec 9, 4:05 PM" in this Mac's time zone, from an ISO time with an offset. */
function localWhen(iso: string): string {
  const t = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  const day = `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`
  return `${fmtDay(day, false)}, ${fmtClock(`${t.getHours()}:${t.getMinutes()}`)}`
}

export default function DraftCard({ item, onChanged, showName = true }: Props) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(item.body)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [opened, setOpened] = useState(false)   // tapped "Send on WhatsApp": ask whether it went

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      setEditing(false)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  const path = `/outbox/${item.id}`
  const written = item.occasion_id === null && item.label !== null
  const due = daysFromToday(item.send_on)
  const onWhatsApp = Boolean(item.whatsapp)
  const canSendNow = item.status === 'approved' && due <= 0 && due >= -1 && !onWhatsApp
  const tapToSend = item.status === 'approved' && item.whatsapp?.due
  const unsent = item.status === 'draft' || item.status === 'approved' || item.status === 'failed'
  const changedText = text.trim() !== item.body.trim()
  // Notes are written for the terminal. Here the tag dropdown does the switching.
  const note = item.note && item.tag_choices.length > 1
    ? item.note.replace(/\s*To switch: crm message choose \S+ <tag>/, ' Pick another with “Use tag…”.')
    : item.note

  return (
    <article className={`card draft status-${item.status}`}>
      <header className="draft-head">
        <div>
          {showName && <strong>{item.name}</strong>}
          {showName && item.kind === 'group' && <span className="badge">group</span>}
          <span className={showName ? 'muted' : ''}>
            {showName && ' · '}{item.label ?? 'occasion removed'}
          </span>
        </div>
        <div className="muted small">
          #{item.id} · {friendlyDay(item.send_on)}
          {item.local_send && (
            <div title={item.local_send.timezone}>
              {item.local_send.their_until
                ? <>between {fmtClock(item.local_send.their_time)} and {fmtClock(item.local_send.their_until)} their
                  time (from {localWhen(item.local_send.your_time)} here)</>
                : <>at {fmtClock(item.local_send.their_time)} their time ({localWhen(item.local_send.your_time)} here)</>}
            </div>
          )}
          {item.send_window && (
            <div>between {fmtClock(item.send_window.from)} and {fmtClock(item.send_window.until)}</div>
          )}
          {onWhatsApp && <div>on WhatsApp: you send it (one tap)</div>}
          {item.holiday_time && (
            <div title={item.holiday_time.timezone ?? undefined}>
              at {fmtClock(item.holiday_time.at)}{item.holiday_time.timezone
                ? <> their time ({localWhen(item.holiday_time.your_time)} here)</> : null} · the holiday's own time
            </div>
          )}
        </div>
      </header>

      {editing ? (
        <div className="stack">
          <textarea value={text} rows={Math.max(3, text.split('\n').length + 1)}
            onChange={(e) => setText(e.target.value)} autoFocus />
          {item.status === 'approved' && (
            <p className="muted small">Saving sends it back to draft so you approve the new text.</p>
          )}
        </div>
      ) : (
        <p className="body">{item.body}</p>
      )}

      <div className="meta small">
        {written
          ? <span className="badge" title="A one-off message you wrote">written</span>
          : item.source && (
            <span className={`badge source-${item.source}`} title={SOURCE_HELP[item.source]}>
              {item.source}
            </span>
          )}
        <span className={`badge st-${item.status}`}>{item.status}</span>
        {item.sent_at && <span className="muted">sent {fmtDateTime(item.sent_at)}
          {item.sent_via === 'whatsapp' && ' on WhatsApp'}</span>}
      </div>

      {note && unsent && <p className="note">⚑ {note}</p>}
      {item.error && <p className="error small">{item.error}</p>}
      {item.status === 'unknown' && (
        <p className="note">
          The send timed out, so it may or may not have gone out. Check Messages, then say
          what happened. It is never re-sent on its own.
        </p>
      )}
      {error && <p className="error">{error}</p>}

      <div className="actions">
        {editing ? (
          <>
            <button className="primary" disabled={busy || !text.trim() || !changedText}
              onClick={() => run(() => patch(path, { body: text }))}>Save</button>
            <button disabled={busy} onClick={() => { setEditing(false); setText(item.body) }}>
              Cancel
            </button>
          </>
        ) : (
          <>
            {item.status === 'draft' && (
              <button className="primary" disabled={busy}
                onClick={() => run(() => post(`${path}/approve`))}>Approve</button>
            )}
            {item.status === 'failed' && (
              <button className="primary" disabled={busy}
                onClick={() => run(() => post(`${path}/approve`))}>Retry</button>
            )}
            {tapToSend && !opened && item.whatsapp?.app_link && (
              <a className="button-link primary-link" href={item.whatsapp.app_link}
                onClick={() => setOpened(true)}>Send on WhatsApp</a>
            )}
            {tapToSend && opened && (
              <>
                <span className="small">Did it send?</span>
                <button className="primary" disabled={busy}
                  onClick={() => run(() => post(`${path}/whatsapp-sent`))}>Yes, mark sent</button>
                <button disabled={busy} onClick={() => setOpened(false)}>No</button>
              </>
            )}
            {tapToSend && !opened && (
              <button disabled={busy} title="Already sent it on WhatsApp"
                onClick={() => run(() => post(`${path}/whatsapp-sent`))}>Mark sent</button>
            )}
            {item.status === 'sent' && item.sent_via === 'whatsapp' && (
              <button disabled={busy} title="Back to approved, to send it again"
                onClick={() => run(() => post(`${path}/whatsapp-undo`))}>Not sent after all</button>
            )}
            {canSendNow && (
              <SendNowButton outboxId={item.id} name={item.name} body={item.body}
                onDone={onChanged} />
            )}
            {unsent && <button disabled={busy} onClick={() => setEditing(true)}>Edit</button>}
            {unsent && item.occasion_id !== null && (
              <button disabled={busy} title="Write it again from its message source"
                onClick={() => run(() => post(`${path}/redraft`))}>Redraft</button>
            )}
            {unsent && item.source === 'pool' && (
              <button disabled={busy} title="Pick a different message from the pool"
                onClick={() => run(() => post(`${path}/reroll`))}>Reroll</button>
            )}
            {unsent && item.tag_choices.length > 1 && (
              <select disabled={busy} value="" aria-label="Use another tag's message"
                onChange={(e) => e.target.value &&
                  run(() => post(`${path}/choose`, { tag: e.target.value }))}>
                <option value="">Use tag…</option>
                {item.tag_choices.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            )}
            {unsent && (
              <button className="danger-quiet" disabled={busy}
                onClick={() => run(() => post(`${path}/skip`))}>Skip</button>
            )}
            {item.status === 'skipped' && (
              <button disabled={busy} onClick={() => run(() => post(`${path}/unskip`))}>
                Unskip
              </button>
            )}
            {item.status === 'unknown' && (
              <>
                <button disabled={busy}
                  onClick={() => run(() => post(`${path}/resolve`, { outcome: 'sent' }))}>
                  It was sent
                </button>
                <button disabled={busy}
                  onClick={() => run(() => post(`${path}/resolve`, { outcome: 'failed' }))}>
                  It wasn't sent
                </button>
              </>
            )}
          </>
        )}
      </div>
      {tapToSend && !opened && item.whatsapp?.web_link && (
        <p className="muted small">No WhatsApp app on this device? <a href={item.whatsapp.web_link}
          target="_blank" rel="noreferrer" onClick={() => setOpened(true)}>Open in WhatsApp Web</a> (the message
          goes to whatsapp.com in the address).</p>
      )}
    </article>
  )
}
