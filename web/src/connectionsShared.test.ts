import { describe, expect, test } from 'vitest'
import { fillCircle, kindLabel, personOptions } from './connectionsShared.ts'
import type { Contact } from './types.ts'

describe('fillCircle (the message-a-circle preview)', () => {
  test('fills first, last, name and circle', () => {
    expect(fillCircle('{first} {last} / {name} / {circle}', 'Grace Mei Liu', 'Book club'))
      .toBe('Grace Liu / Grace Mei Liu / Book club')
  })

  test('a one-word name has no last name', () => {
    expect(fillCircle('Hi {first}{last}!', 'Cher', 'Friends')).toBe('Hi Cher!')
  })

  test('extra spaces in a name are ignored', () => {
    expect(fillCircle('{first}-{last}', '  Ada   Lovelace ', 'x')).toBe('Ada-Lovelace')
  })

  test('the same placeholder twice, and unknown ones left alone', () => {
    expect(fillCircle('{first}, {first}! {when}', 'Sam Ojo', 'x')).toBe('Sam, Sam! {when}')
  })
})

const contact = (id: number, name: string, extra: Partial<Contact> = {}): Contact =>
  ({ id, name, kind: 'person', is_me: false, archived_at: null, nickname: null, ...extra }) as Contact

describe('personOptions', () => {
  const contacts = [
    contact(1, 'Zoe'),
    contact(2, 'Me Myself', { is_me: true }),
    contact(3, 'Amy', { nickname: 'Ames' }),
    contact(4, 'Old Friend', { archived_at: '2026-01-01' }),
    contact(5, 'Family chat', { kind: 'group' }),
  ]

  test('people only, by name: not you, archived people or group chats', () => {
    expect(personOptions(contacts).map((o) => o.name)).toEqual(['Amy', 'Zoe'])
    expect(personOptions(contacts)[0].sub).toBe('Ames')
  })

  test('"You" first when asked, and anyone can be left out', () => {
    expect(personOptions(contacts, { withMe: true }).map((o) => o.name)).toEqual(['You', 'Amy', 'Zoe'])
    expect(personOptions(contacts, { withMe: true, without: [2, 1] }).map((o) => o.name)).toEqual(['Amy'])
  })
})

test('kindLabel', () => {
  expect(kindLabel('close')).toBe('Close friends')
  expect(kindLabel('work')).toBe('Work together')
})
