import type { CalendarEvent } from './types.ts'

/** Where a chip in the grid goes: the page you'd change that item on. */
export function chipHref(e: CalendarEvent): string | null {
  switch (e.kind) {
    case 'event': return e.event_id ? `/events/${e.event_id}` : null
    case 'holiday': return e.holiday_id ? `/holidays/${e.holiday_id}` : null
    case 'message': return '/drafts'
    case 'reach_out': return '/reach-out'
    case 'birthday':
    case 'anniversary':
      if (!e.contact_id) return null
      return e.relation_id ? `/contacts/${e.contact_id}?tab=people` : `/contacts/${e.contact_id}`
    default: return e.contact_id ? `/contacts/${e.contact_id}` : null
  }
}
