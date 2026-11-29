import type { SendResult, TagChanges } from './types.ts'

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

/** What a tag change did to who gets which holidays, e.g. "Gave 2 holiday(s)". */
export function describeChanges(c: Partial<TagChanges>): string {
  const parts: string[] = []
  if (c.added) parts.push(`gave ${c.added} holiday occasion(s)`)
  if (c.removed) parts.push(`took back ${c.removed}`)
  if (c.retired) parts.push(`skipped ${c.retired} pending message(s)`)
  return parts.length ? parts.join(', ').replace(/^./, (m) => m.toUpperCase()) + '.' : ''
}

/** Holidays and tags are addressed by name in the API; names can hold spaces and '. */
export const enc = encodeURIComponent
