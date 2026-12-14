import { Link } from 'react-router'
import type { CalendarEvent } from '../types.ts'

/** "Sam’s birthday", "Your birthday", "Sam and Jo’s anniversary", "Your anniversary with
 *  Jo": whose date it is, each name linking to their page. */
export default function DatePhrase({ e, what }: { e: CalendarEvent; what: string }) {
  const link = (id: number | undefined, text: string) =>
    id ? <Link to={`/contacts/${id}`}>{text}</Link> : <>{text}</>
  const other = e.with
  if (e.me) {
    return other
      ? <>{link(e.contact_id, 'Your')} {what} with {link(other.contact_id, other.name)}</>
      : <>{link(e.contact_id, 'Your')} {what}</>
  }
  return other
    ? <>{link(e.contact_id, e.name ?? '')} and {link(other.contact_id, other.name)}’s {what}</>
    : <>{link(e.contact_id, e.name ?? '')}’s {what}</>
}
