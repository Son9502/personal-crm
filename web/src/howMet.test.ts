import { expect, test } from 'vitest'
import { metWhen, sentenceOf } from './howMet.ts'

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
