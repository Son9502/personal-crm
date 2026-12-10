import { post } from '../api.ts'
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
}

/** Sends one approved message now, after confirming the exact text. */
export default function SendNowButton({ outboxId, name, body, onDone, attachment = null }: Props) {
  const { paused } = useSendStatus()
  const { run, busy, error } = useAction()

  async function send() {
    if (!window.confirm(`Send this to ${name} now?${attachment ? `\n\n📎 with its ${WORDS[attachment]} (first)` : ''}\n\n${body.trim() || '(no text, just the file)'}`)) return
    const result = await run(() => post<SendResult>(`/outbox/${outboxId}/send`))
    if (result) onDone(describeSend(result))
  }

  return (
    <>
      <button className="primary" disabled={busy || paused} onClick={send}
        title={paused ? 'Sending is paused (CRM_PAUSE=1)' : 'Send it now instead of at the next run'}>
        {busy ? 'Sending…' : 'Send now'}
      </button>
      {busy && attachment && <span className="muted small">a {WORDS[attachment]} can take up to a minute and a half</span>}
      {error && <span className="error small">{error}</span>}
    </>
  )
}
