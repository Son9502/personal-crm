import type { SendStatus } from '../types.ts'

/** Paused / Demo / Dry run, when any is on: in the sidebar, and at the top on a phone. */
export default function StatusPills({ status }: { status: SendStatus }) {
  if (!status.paused && !status.demo && !status.dry_run) return null
  return (
    <span className="pills">
      {status.paused && <span className="pill warn" title="CRM_PAUSE=1 in .env">Sending paused</span>}
      {status.demo && (
        <span className="pill" title="crm demo: made-up people; nothing is sent, nothing of yours is read">Demo</span>
      )}
      {status.dry_run && !status.paused && !status.demo && (
        <span className="pill" title="CRM_DRY_RUN=1: messages are only printed">Dry run</span>
      )}
    </span>
  )
}
