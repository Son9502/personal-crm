import { useState, type FormEvent } from 'react'
import { ApiError, post, putFile } from '../api.ts'
import { ATTACHMENT_TYPES, attachmentProblem } from '../attachments.ts'
import Improve from './Improve.tsx'
import { todayIso } from '../dates.ts'
import { useSendStatus } from '../status.ts'
import type { OutboxItem, SendResult } from '../types.ts'
import { useAction } from '../useAction.ts'
import { describeSend } from '../format.ts'
import { fmtClock, fmtDay } from '../prefs.ts'

interface Props {
  contactId: number
  /** Full name: shown when confirming who gets it. */
  name: string
  /** What you call them, for the placeholder. */
  callName: string
  onDone: (message: string) => void
  /** One-tap WhatsApp contact: approving puts it in Drafts → WhatsApp; nothing sends from here. */
  whatsapp?: boolean
}

/** Write a one-off message: save it as a draft, approve it for a later date, or send it
 *  now (after confirming the exact text). Nothing is sent without that confirmation. */
export default function Composer({ contactId, name, callName, onDone, whatsapp = false }: Props) {
  const { paused, dry_run } = useSendStatus()
  const { run, busy, error } = useAction()
  const [body, setBody] = useState('')
  const [sendOn, setSendOn] = useState(todayIso())
  const [label, setLabel] = useState('')
  const [sendAt, setSendAt] = useState('')     // "HH:MM", or '' for the daily run time
  const [file, setFile] = useState<File | null>(null)
  const [improving, setImproving] = useState(false)
  const [fileKey, setFileKey] = useState(0)  // clears the file input on reset
  const canAttach = !whatsapp   // people and group chats; WhatsApp only takes the text
  const today = sendOn === todayIso()
  const empty = !body.trim() && !(file && canAttach)   // a file alone is a message too
  const at = sendAt && !whatsapp ? sendAt : ''

  async function create(): Promise<OutboxItem> {
    const attached = canAttach ? file : null
    const problem = attached && attachmentProblem(attached)
    if (problem) throw new ApiError(400, problem)
    const made = await post<OutboxItem>(`/contacts/${contactId}/messages`,
      { body, send_on: sendOn, label: label || null, send_at: at || null, attachment_follows: !!attached })
    if (attached) {
      try {
        await putFile(`/outbox/${made.id}/attachment`, attached)
      } catch (err) {
        await post(`/outbox/${made.id}/skip`).catch(() => {})   // all or nothing
        throw err
      }
    }
    return made
  }

  function reset() {
    setBody('')
    setLabel('')
    setSendAt('')
    setFile(null)
    setFileKey((k) => k + 1)
    setSendOn(todayIso())
  }

  async function saveDraft(e: FormEvent) {
    e.preventDefault()
    const made = await run(create)
    if (made) {
      reset()
      onDone(`Saved as draft #${made.id}. Approve it when you're ready.`)
    }
  }

  async function approveForLater() {
    const done = await run(async () => {
      const made = await create()
      await post(`/outbox/${made.id}/approve`)
      return made
    })
    if (done) {
      reset()
      onDone(whatsapp
        ? `Approved #${done.id}: on ${fmtDay(done.send_on)} it waits in Drafts → WhatsApp for you to send.`
        : at
          ? `Approved #${done.id}: it goes out on ${fmtDay(done.send_on)} at ${fmtClock(at)}.`
          : `Approved #${done.id}: it goes out on ${fmtDay(done.send_on)} with the daily run.`)
    }
  }

  async function sendNow() {
    if (!window.confirm(`Send this to ${name} now?${file && canAttach ? `\n\n📎 ${file.name}` : ''}\n\n${body.trim() || '(no text, just the file)'}`)) return
    const result = await run(async () => {
      const made = await create()
      await post(`/outbox/${made.id}/approve`)
      return post<SendResult>(`/outbox/${made.id}/send`)
    })
    if (result) {
      reset()
      onDone(describeSend(result))
    }
  }

  return (
    <form className="card stack" onSubmit={saveDraft}>
      <h2>Write a message</h2>
      <textarea aria-label={`Message to ${name}`} rows={3} value={body} disabled={busy}
        onChange={(e) => setBody(e.target.value)} placeholder={`Hey ${callName}…`} />
      {improving ? (
        <Improve text={body} contactId={contactId} onUse={(t) => { setBody(t) }} onClose={() => setImproving(false)} />
      ) : body.trim() && (
        <div><button type="button" className="link small" disabled={busy} onClick={() => setImproving(true)}
          title="Fix typos, other versions, shorter, warmer or personal: from the model on this Mac">Improve…</button></div>
      )}
      <div className="filters">
        <div className="field">
          <label htmlFor="write-on">Send on</label>
          <input id="write-on" type="date" min={todayIso()} value={sendOn} disabled={busy}
            onChange={(e) => setSendOn(e.target.value)} />
        </div>
        {!whatsapp && (
          <div className="field">
            <label htmlFor="write-at" title="Empty: with the daily run. Their time, if they have a time zone">
              At (optional)</label>
            <input id="write-at" type="time" value={sendAt} disabled={busy}
              onChange={(e) => setSendAt(e.target.value)} />
          </div>
        )}
        {canAttach && (
          <div className="field">
            <label htmlFor="write-attach" title="A photo, video, audio file or PDF, sent before the text">Attachment (optional)</label>
            <input key={fileKey} id="write-attach" type="file" accept={ATTACHMENT_TYPES} disabled={busy}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </div>
        )}
        <div className="field grow">
          <label htmlFor="write-label">What it's for (optional)</label>
          <input id="write-label" value={label} disabled={busy} onChange={(e) => setLabel(e.target.value)}
            placeholder="Message" />
        </div>
      </div>
      {paused && !whatsapp && <p className="note">Sending is paused (CRM_PAUSE=1), so Send now is off.</p>}
      {dry_run && !paused && !whatsapp && (
        <p className="note">Dry run (CRM_DRY_RUN=1): Send now only prints the message.</p>
      )}
      {error && <p className="error">{error}</p>}
      <div className="actions">
        <button disabled={busy || empty}>Save as draft</button>
        {today && !whatsapp && !at ? (
          <button type="button" className="primary" disabled={busy || empty || paused}
            onClick={sendNow}>Send now…</button>
        ) : (
          <button type="button" className="primary" disabled={busy || empty || !sendOn}
            onClick={approveForLater}>{whatsapp && today ? 'Approve, to send on WhatsApp'
              : `Approve for ${today ? 'today' : sendOn}${at ? ` at ${fmtClock(at)}` : ''}`}</button>
        )}
      </div>
    </form>
  )
}
