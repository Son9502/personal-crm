// How a contact's messages go, in words: WhatsApp, or iMessage / SMS (set by you, or picked
// from your history with them, with the counts that decided it).
import type { ContactDetail } from './types.ts'

const NAMES: Record<string, string> = { imessage: 'iMessage', sms: 'SMS', rcs: 'SMS' }

type Channel = Pick<ContactDetail, 'kind' | 'handle' | 'service' | 'detected_service' | 'send_via'
  | 'service_counts'>

/** "auto: iMessage (120 of 130 messages this year)", "SMS (set by you)", "WhatsApp (one tap)".
 *  null for a group chat (its id says how it goes). Mirrors the server's choice: a detected
 *  RCS goes as SMS; an email can only take iMessage. */
export function serviceText(c: Channel): string | null {
  if (c.kind === 'group') return null
  if (c.send_via === 'whatsapp') return 'WhatsApp (one tap)'
  if (c.service) return `${NAMES[c.service] ?? c.service} (set by you)`
  let auto = NAMES[c.detected_service ?? ''] ?? 'iMessage'
  if (auto === 'SMS' && c.handle.includes('@')) auto = 'iMessage'
  const n = c.service_counts
  if (!n) return `auto: ${auto}`   // not counted yet (no sync since updating), or no history at all
  const total = n.imessage + n.sms
  if (total === 0) return `auto: ${auto} (no messages with them this year)`
  const used = auto === 'SMS' ? n.sms : n.imessage
  return `auto: ${auto} (${used} of ${total} message${total === 1 ? '' : 's'} this year)`
}
