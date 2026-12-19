import { expect, test } from 'vitest'
import { wordDiff, type DiffPart } from './wordDiff.ts'

const side = (parts: DiffPart[], op: 'add' | 'del') => parts.filter((p) => p.op !== op).map((p) => p.text).join('')

test('a typo fixed: the old word out, the new one in, the rest the same', () => {
  expect(wordDiff('hope its a grate one', 'hope it\'s a great one')).toEqual([
    { op: 'same', text: 'hope ' }, { op: 'add', text: 'it\'s ' }, { op: 'del', text: 'its ' },
    { op: 'same', text: 'a ' }, { op: 'add', text: 'great ' }, { op: 'del', text: 'grate ' }, { op: 'same', text: 'one' },
  ])
})

test('the new text comes back exactly (line breaks too); the old one word for word', () => {
  const before = 'merry xmas maya!!\nhope u and the fam have a grate one'
  const after = 'merry xmas Maya!!\nhope u and the fam have a great one 🎄'
  const parts = wordDiff(before, after)
  expect(side(parts, 'del')).toBe(after)
  const squash = (s: string) => s.split(/\s+/).filter(Boolean).join(' ')
  expect(squash(side(parts, 'add'))).toBe(squash(before))
})

test('nothing changed, everything new, and empty', () => {
  expect(wordDiff('see u fri', 'see u fri')).toEqual([{ op: 'same', text: 'see u fri' }])
  expect(wordDiff('', 'hi there')).toEqual([{ op: 'add', text: 'hi there' }])
  expect(wordDiff('hi', '')).toEqual([{ op: 'del', text: 'hi' }])
  expect(wordDiff('', '')).toEqual([])
})

test('a change of spacing only is no change of words', () => {
  expect(wordDiff('hi  there', 'hi there').every((p) => p.op === 'same')).toBe(true)
})
