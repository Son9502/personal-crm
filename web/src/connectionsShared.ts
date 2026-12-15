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

export type Spacing = 'dense' | 'normal' | 'spread'
/** How far apart the map lays people out, compared with the size of their names. */
export const SPACINGS: { key: Spacing; label: string; scale: number }[] = [
  { key: 'dense', label: 'Dense', scale: 0.6 },
  { key: 'normal', label: 'Normal', scale: 1 },
  { key: 'spread', label: 'Spread out', scale: 1.7 },
]

/** A preview of what {first} {last} {name} {circle} become for someone, from their full
 *  name. The drafts themselves are filled on the server, where a nickname wins. */
export function fillCircle(text: string, name: string, circle: string): string {
  const words = name.trim().split(/\s+/)
  const parts: Record<string, string> = { first: words[0] ?? '', last: words.length > 1 ? words.at(-1)! : '', name, circle }
  return text.replace(/\{(first|last|name|circle)\}/g, (_, k: string) => parts[k])
}
