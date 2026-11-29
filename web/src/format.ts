import type { SendResult } from './types.ts'

/** "family, college" -> ["family", "college"] */
export function splitTags(text: string): string[] {
  return text.split(',').map((t) => t.trim()).filter(Boolean)
}

/** What a send-now result means, in words. */
export function describeSend(r: SendResult): string {
  switch (r.outcome) {
    case 'sent': return 'Sent.'
    case 'dry run': return 'Dry run (CRM_DRY_RUN=1): only printed in the crm serve terminal, not sent.'
    case 'unknown': return 'The send timed out, so it may or may not have gone out. Check Messages.'
    case 'failed': return `Not sent: ${r.error ?? 'unknown error'}`
  }
}
