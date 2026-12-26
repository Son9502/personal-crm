import { expect, test } from 'vitest'
import { lookedUp } from './ask.ts'

test('what it checked, in plain words', () => {
  expect(lookedUp([])).toBe('')
  expect(lookedUp([
    { tool: 'who_to_reach_out_to', args: {} },
    { tool: 'coming_up', args: { days: 7 } },
    { tool: 'about_person', args: { name: 'Maya' } },
    { tool: 'people_in_tag', args: { tag: 'family' } },
    { tool: 'about_person', args: { id: 4 } },
    { tool: 'who_to_reach_out_to', args: { tag: '' } },
    { tool: 'something_new', args: {} },
  ])).toBe('who’s due, what’s coming up (7 days), looked up (Maya), the tag (family), looked up (4), who’s due, something_new')
})
