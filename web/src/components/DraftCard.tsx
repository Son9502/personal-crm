import { useEffect, useState } from 'react'
import { ApiError, patch, post } from '../api.ts'
import { daysFromToday, friendlyDay } from '../dates.ts'
import { WORDS } from '../attachments.ts'
import type { OutboxItem } from '../types.ts'
import AttachmentBox from './AttachmentBox.tsx'
import Improve from './Improve.tsx'
import Avatar from './Avatar.tsx'
import { usePhotoIds } from '../photoIds.ts'
import SendNowButton from './SendNowButton.tsx'
import { fmtClock, fmtDateTime } from '../prefs.ts'
import { localSendText, localWhen, sendTimeText } from '../sendTimes.ts'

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

export default function DraftCard({ item, onChanged, showName = true }: Props) {
  const photoIds = usePhotoIds()
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(item.body)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [opened, setOpened] = useState(false)   // tapped "Send on WhatsApp": ask whether it went
  const [timing, setTiming] = useState(false)   // choosing its own send time
  const [sendAt, setSendAt] = useState(item.send_at ?? '')
  const [improving, setImproving] = useState(false)   // the Improve panel is open

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true)
    setError(null)
    try {
      await action()
      setEditing(false)
      setTiming(false)
      onChanged()
      return true
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong')
      return false
    } finally {
      setBusy(false)
    }
  }

  const path = `/outbox/${item.id}`
  const written = item.occasion_id === null && item.label !== null
  const due = daysFromToday(item.send_on)
  const onWhatsApp = Boolean(item.whatsapp)
  const dueNow = due <= 0 && due >= -1 && !onWhatsApp
  const canSendNow = item.status === 'approved' && dueNow
  // a draft due today (e.g. back to draft after adding a file): approve and send in one go
  const canApproveAndSend = item.status === 'draft' && dueNow
  const tapToSend = item.status === 'approved' && item.whatsapp?.due
  const unsent = item.status === 'draft' || item.status === 'approved' || item.status === 'failed'
  const changedText = text.trim() !== item.body.trim()
  // Still going: look again until it's done (an attachment waits up to a minute and a half for
  // Messages; a confirmed attachment's text follows within the 5-minute check).
  useEffect(() => {
    if (!item.progress) return
    const every = item.progress === 'sending' ? 5000 : 30000
    const timer = window.setInterval(() => onChanged(), every)
    return () => window.clearInterval(timer)
  }, [item.progress, onChanged])
  // Notes are written for the terminal. Here the tag dropdown does the switching.
  const note = item.note && item.tag_choices.length > 1
    ? item.note.replace(/\s*To switch: crm message choose \S+ <tag>/, ' Pick another with “Use tag…”.')
    : item.note

  return (
    <article className={`card draft status-${item.status}`}>
      <header className="draft-head">
        <div className="with-face">
          {showName && <Avatar id={item.contact_id} name={item.name} photoId={photoIds.get(item.contact_id)}
            kind={item.kind} size={32} />}
          <div>
          {showName && <strong>{item.name}</strong>}
          {showName && item.kind === 'group' && <span className="badge">group</span>}
          <span className={showName ? 'muted' : ''}>
            {showName && ' · '}{item.label ?? 'occasion removed'}
          </span>
          </div>
        </div>
        <div className="muted small">
          #{item.id} · {friendlyDay(item.send_on)}
          {item.local_send && (
            <div title={item.local_send.timezone}>
              {localSendText(item.local_send)}
            </div>
          )}
          {item.send_window && (
            <div>between {fmtClock(item.send_window.from)} and {fmtClock(item.send_window.until)}</div>
          )}
          {onWhatsApp && <div>on WhatsApp: you send it (one tap)</div>}
          {item.send_time && (
            <div title={item.send_time.timezone ?? undefined}>
              {sendTimeText(item.send_time)}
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
          {item.attachment && (
            <p className="muted small">Leave it empty to send just the {WORDS[item.attachment]}.</p>
          )}
        </div>
      ) : (
        item.body.trim()
          ? <p className="body">{item.body}</p>
          : <p className="body muted">Just the {item.attachment ? WORDS[item.attachment] : 'attachment'}, no text.</p>
      )}

      {improving && !editing && (
        <Improve text={item.body} outboxId={item.id} onClose={() => setImproving(false)}
          onUse={(t) => run(() => patch(path, { body: t }))} />
      )}
      {item.status === 'approved' && improving && !editing && (
        <p className="muted small">Using one sends it back to draft, so you approve the new text.</p>
      )}

      {!editing && <AttachmentBox item={item} onChanged={onChanged} />}

      {timing && (
        <div className="filters">
          <div className="field">
            <label htmlFor={`at-${item.id}`}>Send at</label>
            <input id={`at-${item.id}`} type="time" value={sendAt} disabled={busy} autoFocus
              onChange={(e) => setSendAt(e.target.value)} />
          </div>
          <p className="muted small grow">
            On {friendlyDay(item.send_on)}{item.timezone ? ', their time' : ''}, instead of with the daily
            run, even after 9 PM. It stays {item.status}. If the Mac is asleep then, it goes when it wakes.
          </p>
        </div>
      )}

      <div className="meta small">
        {written
          ? <span className="badge" title="A one-off message you wrote">written</span>
          : item.source && (
            <span className={`badge source-${item.source}`} title={SOURCE_HELP[item.source]}>
              {item.source}
            </span>
          )}
        <span className={`badge st-${item.status}`}>
          {item.progress === 'sending' ? 'sending' : item.progress === 'photo_pending' ? `${item.attachment ? WORDS[item.attachment] : 'attachment'} sent${item.body.trim() ? ', text next' : ', confirming'}` : item.status}
        </span>
        {item.sent_at && <span className="muted">sent {fmtDateTime(item.sent_at)}
          {item.sent_via === 'whatsapp' && ' on WhatsApp'}</span>}
      </div>

      {note && unsent && <p className="note">⚑ {note}</p>}
      {item.error && !item.progress && <p className="error small">{item.error}</p>}
      {item.progress === 'sending' && (
        <p className="note">Sending now{item.attachment ? `: a ${WORDS[item.attachment]} can take up to a minute and a half` : ''}…</p>
      )}
      {item.progress === 'photo_pending' && (
        <p className="note">
          The {item.attachment ? WORDS[item.attachment] : 'attachment'} is with Messages but not confirmed yet.
          {item.body.trim() ? ' The text goes as soon as it is' : ' It counts as sent as soon as it is'} (checked
          every 5 minutes). Nothing is sent twice.
        </p>
      )}
      {item.status === 'unknown' && !item.progress && (
        <p className="note">
          The send timed out, so it may or may not have gone out. Check Messages, then say
          what happened. It is never re-sent on its own.
        </p>
      )}
      {error && <p className="error">{error}</p>}

      <div className="actions">
        {timing ? (
          <>
            <button className="primary" disabled={busy || !sendAt || sendAt === item.send_at}
              onClick={() => run(() => patch(`${path}/send-time`, { send_at: sendAt }))}>Save time</button>
            {item.send_at && (
              <button disabled={busy} title="Back to the holiday's time or the daily run time"
                onClick={() => run(() => patch(`${path}/send-time`, { send_at: '' }))}>Clear time</button>
            )}
            <button disabled={busy} onClick={() => { setTiming(false); setSendAt(item.send_at ?? '') }}>
              Cancel
            </button>
          </>
        ) : editing ? (
          <>
            <button className="primary" disabled={busy || (!text.trim() && !item.attachment) || !changedText}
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
            {(canSendNow || canApproveAndSend) && (
              <SendNowButton outboxId={item.id} name={item.name} body={item.body} attachment={item.attachment ?? null}
                approveFirst={canApproveAndSend} onDone={onChanged} />
            )}
            {unsent && <button disabled={busy} onClick={() => setEditing(true)}>Edit</button>}
            {unsent && item.body.trim() && !improving && (
              <button disabled={busy} title="Fix typos, other versions, shorter, warmer or personal: from the model on this Mac"
                onClick={() => setImproving(true)}>Improve</button>
            )}
            {unsent && !onWhatsApp && (
              <button disabled={busy} title="Send it at a time of your choosing on its day"
                onClick={() => setTiming(true)}>{item.send_at ? 'Change time' : 'Set time'}</button>
            )}
            {unsent && item.occasion_id !== null && (
              <button disabled={busy} title="Write it again from its message source"
                onClick={() => run(() => post(`${path}/redraft`))}>Redraft</button>
            )}
            {unsent && (item.source === 'pool' || item.source === 'tag') && (
              <button disabled={busy} title={item.source === 'tag' ? 'Pick a different one of the tag’s messages'
                : 'Pick a different message from the pool'}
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
            {item.status === 'unknown' && !item.progress && (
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
      {item.whatsapp?.nudged_at && item.status === 'approved' && (
        <p className="muted small">Carmen texted you to send it ({fmtDateTime(item.whatsapp.nudged_at)}).</p>
      )}
      {item.whatsapp?.nudge_at && !item.whatsapp.nudged_at && (
        <p className="muted small">Carmen texts you to send it at {localWhen(item.whatsapp.nudge_at)}
          {item.status === 'draft' ? ', once it’s approved' : ''}.</p>
      )}
      {tapToSend && !opened && item.whatsapp?.web_link && (
        <p className="muted small">No WhatsApp app on this device? <a href={item.whatsapp.web_link}
          target="_blank" rel="noreferrer" onClick={() => setOpened(true)}>Open in WhatsApp Web</a> (the message
          goes to whatsapp.com in the address).</p>
      )}
    </article>
  )
}
