import { expect, test } from 'vitest'
import { sentence } from './format.ts'

test('sentence: capitalises the first letter only', () => {
  expect(sentence('only in touch around Christmas and New Year')).toBe('Only in touch around Christmas and New Year')
  expect(sentence("only in touch around Mother's Day")).toBe("Only in touch around Mother's Day")
})

test('sentence: already capitalised, empty and non-letters are left alone', () => {
  expect(sentence('Easter')).toBe('Easter')
  expect(sentence('')).toBe('')
  expect(sentence('4 of 4 days')).toBe('4 of 4 days')
})
