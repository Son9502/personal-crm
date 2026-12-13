import { ApiError, post } from '../api.ts'
import { useSendStatus } from '../status.ts'
import { describeSend } from '../format.ts'
import { WORDS } from '../attachments.ts'
import type { AttachmentKind, SendResult } from '../types.ts'
import { useAction } from '../useAction.ts'

interface Props {
  outboxId: number
  name: string
  body: string
  onDone: (message: string) => void
  /** What it has attached: sending waits for Messages to confirm it (up to a minute and a half). */
  attachment?: AttachmentKind | null
  /** A draft: approve it first, in the same step (after the same confirm). */
  approveFirst?: boolean
}

/** Sends one approved message now (or approves a draft and sends it), after confirming
 *  the exact text. */
export default function SendNowButton({ outboxId, name, body, onDone, attachment = null, approveFirst = false }: Props) {
  const { paused } = useSendStatus()
  const { run, busy, error } = useAction()

  async function send() {
    if (!window.confirm(`Send this to ${name} now?${attachment ? `\n\n📎 with its ${WORDS[attachment]} (first)` : ''}\n\n${body.trim() || '(no text, just the file)'}`)) return
    let notSent: string | null = null
    const result = await run(async () => {
      if (approveFirst) await post(`/outbox/${outboxId}/approve`)
      try {
        return await post<SendResult>(`/outbox/${outboxId}/send`)
      } catch (err) {
        if (!approveFirst) throw err
        notSent = err instanceof ApiError ? err.message : 'something went wrong'
        return null
      }
    })
    if (result) onDone(describeSend(result))
    else if (notSent) onDone(`Approved, but not sent: ${notSent}`)
  }

  return (
    <>
      <button className={approveFirst ? undefined : 'primary'} disabled={busy || paused} onClick={send}
        title={paused ? 'Sending is paused (CRM_PAUSE=1)' : 'Send it now instead of at the next run'}>
        {busy ? 'Sending…' : approveFirst ? 'Approve and send now' : 'Send now'}
      </button>
      {busy && attachment && <span className="muted small">a {WORDS[attachment]} can take up to a minute and a half</span>}
      {error && <span className="error small">{error}</span>}
    </>
  )
}
