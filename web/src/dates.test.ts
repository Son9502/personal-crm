import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { daysFromToday, friendlyDay, todayIso } from './dates.ts'
import { daysFromToday as dayInDays, gapText, whenText } from './format.ts'

// "Now" is 11:30 PM local time on Mon 14 Dec 2026: late enough that a UTC clock would
// already be on the 15th in the Americas. Everything here should still say the 14th.
beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date(2026, 11, 14, 23, 30))
})
afterEach(() => { vi.useRealTimers() })

describe('days from today (local, not UTC)', () => {
  test('todayIso is the local day', () => {
    expect(todayIso()).toBe('2026-12-14')
  })

  test('counting days', () => {
    expect(daysFromToday('2026-12-14')).toBe(0)
    expect(daysFromToday('2026-12-15')).toBe(1)
    expect(daysFromToday('2026-12-13')).toBe(-1)
    expect(daysFromToday('2027-01-01')).toBe(18)
  })

  test('across a clock change (a 23- or 25-hour day) still counts whole days', () => {
    vi.setSystemTime(new Date(2026, 2, 1, 12, 0))
    expect(daysFromToday('2026-04-01')).toBe(31)
    expect(daysFromToday('2026-11-15')).toBe(259)
  })

  test('a day n days from today', () => {
    expect(dayInDays(0)).toBe('2026-12-14')
    expect(dayInDays(18)).toBe('2027-01-01')
    expect(dayInDays(-14)).toBe('2026-11-30')
  })
})

describe('friendlyDay', () => {
  test.each([
    ['2026-12-14', /Dec 14 · today$/],
    ['2026-12-15', /Dec 15 · tomorrow$/],
    ['2026-12-13', /Dec 13 · yesterday$/],
    ['2026-12-24', /Dec 24 · in 10 days$/],
    ['2026-12-04', /Dec 4 · 10 days ago$/],
    ['2028-02-01', /Feb 1, 2028 · in \d+ days$/],     // far off: with the year
  ])('%s', (day, expected) => {
    expect(friendlyDay(day)).toMatch(expected)
  })
})

describe('words for time', () => {
  test('whenText', () => {
    expect([0, 1, 5, -1, -4].map(whenText)).toEqual(['today', 'tomorrow', 'in 5 days', 'yesterday', '4 days overdue'])
  })

  test('gapText', () => {
    expect([1, 9, 21, 75, 365, 800].map(gapText)).toEqual(['1 day', '9 days', '3 weeks', '3 months', 'a year', '2 years'])
  })
})
