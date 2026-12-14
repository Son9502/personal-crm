import type { PersonOption } from './components/PersonSelect.tsx'
import type { Contact, LinkKind } from './types.ts'

/** How two people know each other, for pickers. */
export const LINK_KINDS: { key: LinkKind; label: string }[] = [
  { key: 'family', label: 'Family' },
  { key: 'friends', label: 'Friends' },
  { key: 'close', label: 'Close friends' },
  { key: 'work', label: 'Work together' },
  { key: 'acquaintances', label: 'Acquaintances' },
  { key: 'other', label: 'Other' },
]

/** People to pick from (not archived, not group chats), "You" first when asked and a
 *  contact is you. */
export function personOptions(contacts: Contact[], { withMe = false, without = [] as number[] } = {}): PersonOption[] {
  const me = contacts.find((c) => c.is_me)
  const people = contacts
    .filter((c) => c.kind === 'person' && !c.is_me && !c.archived_at && !without.includes(c.id))
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((c) => ({ id: c.id, name: c.name, sub: c.nickname }))
  return withMe && me && !without.includes(me.id) ? [{ id: me.id, name: 'You' }, ...people] : people
}

export const kindLabel = (kind: LinkKind): string => LINK_KINDS.find((k) => k.key === kind)?.label ?? kind
