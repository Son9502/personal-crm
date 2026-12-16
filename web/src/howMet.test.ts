import { expect, test } from 'vitest'
import { mentioned, metWhen, sentenceOf } from './howMet.ts'

const none = { place: null, on: null, note: null, through: null, event: null }

test('when: a year, a month or a day, as precise as you said', () => {
  expect(metWhen('2019')).toBe('in 2019')
  expect(metWhen('2019-06')).toBe('in June 2019')
  expect(metWhen('2019-01')).toBe('in January 2019')
  expect(metWhen('2019-09-23')).toMatch(/^on .*2019/)
})

test('the sentence: whatever is known, in order, with no stray commas', () => {
  const jo = { id: 1, name: 'Jo Park' }
  expect(sentenceOf({ ...none, place: 'UW', on: '2019', through: jo }, 'Sam')).toBe('You met Sam at UW in 2019, through Jo Park.')
  expect(sentenceOf({ ...none, place: 'UW' }, 'Sam')).toBe('You met Sam at UW.')
  expect(sentenceOf({ ...none, on: '2019-06' }, 'Sam')).toBe('You met Sam in June 2019.')
  expect(sentenceOf({ ...none, through: jo }, 'Sam')).toBe('You met Sam through Jo Park.')
  expect(sentenceOf({ ...none, note: 'lab partners' }, 'Sam')).toBe('You met Sam.')
})

const person = (id: number, name: string, extra: Record<string, unknown> = {}) =>
  ({ id, name, first: null, nickname: null, kind: 'person', is_me: false, archived_at: null, ...extra })

test('mentioned: whole names in any case, first names and nicknames only as written', () => {
  const people = [person(1, 'Jo Park'), person(2, 'Will Chen'), person(3, 'Priya Raman', { nickname: 'Pree' }),
    person(4, 'Sam Lee'), person(5, 'Samantha Cruz', { first: 'Sam' })]
  const names = (text: string, skip: number[] = []) => mentioned(text, people, skip).map((c) => c.name)
  expect(names('Orientation with jo park and Priya')).toEqual(['Jo Park', 'Priya Raman'])   // whole name first
  expect(names('Jo was there')).toEqual([])                     // two letters: too short to guess from
  expect(names('we will see; william came')).toEqual([])        // not "will", not inside "william"
  expect(names('Will and Pree came')).toEqual(['Priya Raman', 'Will Chen'])
  expect(names('Sam brought snacks')).toEqual(['Sam Lee', 'Samantha Cruz'])   // both Sams: you pick
  expect(names('Sam brought snacks', [4])).toEqual(['Samantha Cruz'])       // skip: already on it
  expect(names('   ')).toEqual([])
})

test('mentioned: never you, archived people or group chats; at most 6', () => {
  const people = [person(1, 'Me Myself', { is_me: true }), person(2, 'Old Friend', { archived_at: '2025-01-01' }),
    person(3, 'Book Club', { kind: 'group' }), ...Array.from({ length: 8 }, (_, i) => person(10 + i, `Ann ${'BCDEFGHI'[i]}`))]
  expect(mentioned('me myself, old friend, book club', people, [])).toEqual([])
  expect(mentioned('Ann came', people, [])).toHaveLength(6)
})
