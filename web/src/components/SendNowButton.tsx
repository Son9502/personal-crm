import { post } from '../api.ts'
import { useSendStatus } from '../status.ts'
import { describeSend } from '../format.ts'
import type { SendResult } from '../types.ts'
import { useAction } from '../useAction.ts'

interface Props {
  outboxId: number
  name: string
  body: string
  onDone: (message: string) => void
}

/** Sends one approved message now, after confirming the exact text. */
export default function SendNowButton({ outboxId, name, body, onDone }: Props) {
  const { paused } = useSendStatus()
  const { run, busy, error } = useAction()

  async function send() {
    if (!window.confirm(`Send this to ${name} now?\n\n${body}`)) return
    const result = await run(() => post<SendResult>(`/outbox/${outboxId}/send`))
    if (result) onDone(describeSend(result))
  }

  return (
    <>
      <button className="primary" disabled={busy || paused} onClick={send}
        title={paused ? 'Sending is paused (CRM_PAUSE=1)' : 'Send it now instead of at the next run'}>
        Send now
      </button>
      {error && <span className="error small">{error}</span>}
    </>
  )
}
