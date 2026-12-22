import { expect, test } from 'vitest'
import { PLACEHOLDERS, sentence } from './format.ts'

test('sentence: capitalises the first letter only', () => {
  expect(sentence('only in touch around Christmas and New Year')).toBe('Only in touch around Christmas and New Year')
  expect(sentence("only in touch around Mother's Day")).toBe("Only in touch around Mother's Day")
})

test('sentence: already capitalised, empty and non-letters are left alone', () => {
  expect(sentence('Easter')).toBe('Easter')
  expect(sentence('')).toBe('')
  expect(sentence('4 of 4 days')).toBe('4 of 4 days')
})

test('PLACEHOLDERS lists every one a holiday message or template can use (drafts.PLACEHOLDERS)', () => {
  const all = ['first', 'last', 'name', 'label', 'greeting', 'years', 'partner', 'kids', 'age', 'nth', 'years_known', 'met_at', 'term']
  expect([...PLACEHOLDERS.matchAll(/\{(\w+)\}/g)].map((m) => m[1])).toEqual(all)
})
