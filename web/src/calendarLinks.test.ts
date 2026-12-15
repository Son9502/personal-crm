import { expect, test } from 'vitest'
import { chipHref } from './calendarLinks.ts'
import type { CalendarEvent } from './types.ts'

const item = (fields: Partial<CalendarEvent>): CalendarEvent =>
  ({ day: '2026-12-14', kind: 'birthday', title: '', ...fields }) as CalendarEvent

test.each([
  ['an event opens the event', { kind: 'event', event_id: 3 }, '/events/3'],
  ['a holiday opens the holiday', { kind: 'holiday', holiday_id: 7 }, '/holidays/7'],
  ['a message opens Drafts', { kind: 'message', outbox_id: 12, contact_id: 4 }, '/drafts'],
  ['a reach-out opens Reach out', { kind: 'reach_out', contact_id: 4 }, '/reach-out'],
  ['a birthday opens the person', { kind: 'birthday', contact_id: 4 }, '/contacts/4'],
  ['an anniversary opens the person', { kind: 'anniversary', contact_id: 4 }, '/contacts/4'],
  ["a relative's birthday opens their People tab", { kind: 'birthday', contact_id: 4, relation_id: 9 }, '/contacts/4?tab=people'],
  ['a reminder opens the person', { kind: 'reminder', contact_id: 4, reminder_id: 2 }, '/contacts/4'],
] as [string, Partial<CalendarEvent>, string][])('%s', (_, fields, href) => {
  expect(chipHref(item(fields))).toBe(href)
})

test('nothing to open gives no link (never /contacts/undefined)', () => {
  expect(chipHref(item({ kind: 'event' }))).toBeNull()
  expect(chipHref(item({ kind: 'holiday' }))).toBeNull()
  expect(chipHref(item({ kind: 'birthday' }))).toBeNull()
  expect(chipHref(item({ kind: 'birthday', relation_id: 9 }))).toBeNull()
  expect(chipHref(item({ kind: 'reminder' }))).toBeNull()
})
