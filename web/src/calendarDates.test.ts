import { describe, expect, test } from 'vitest'
import { addDays, addMonths, daysBetween, isDay, range, toDate, toIso, weekStartOf } from './calendarDates.ts'

// Everything here is a local day (YYYY-MM-DD). Run with TZ=America/Los_Angeles to cross the
// US clock changes (8 Mar and 1 Nov 2026), and TZ=UTC as CI does: results must not change.

describe('addDays', () => {
  test.each([
    ['2026-12-14', 1, '2026-12-15'],
    ['2026-12-31', 1, '2027-01-01'],       // into a new year
    ['2027-01-01', -1, '2026-12-31'],
    ['2026-02-28', 1, '2026-03-01'],       // no Feb 29 in 2026
    ['2028-02-28', 1, '2028-02-29'],       // a leap year
    ['2026-03-07', 1, '2026-03-08'],       // the day the clocks go forward (US)
    ['2026-03-08', 1, '2026-03-09'],
    ['2026-10-31', 2, '2026-11-02'],       // and back
    ['2026-12-14', 0, '2026-12-14'],
    ['2026-12-14', -365, '2025-12-14'],
  ])('%s by %d', (day, n, expected) => {
    expect(addDays(day, n)).toBe(expected)
  })
})

describe('addMonths (to the 1st of that month)', () => {
  test.each([
    ['2026-12-14', 1, '2027-01-01'],
    ['2026-01-31', 1, '2026-02-01'],       // not "Feb 31" rolling into March
    ['2026-03-31', -1, '2026-02-01'],
    ['2026-01-15', -1, '2025-12-01'],
    ['2026-06-10', 12, '2027-06-01'],
  ])('%s by %d', (day, n, expected) => {
    expect(addMonths(day, n)).toBe(expected)
  })
})

describe('weekStartOf', () => {
  test('Sunday-first and Monday-first weeks', () => {
    expect(weekStartOf('2026-12-14', false)).toBe('2026-12-13')   // a Monday
    expect(weekStartOf('2026-12-14', true)).toBe('2026-12-14')
    expect(weekStartOf('2026-12-13', false)).toBe('2026-12-13')   // a Sunday
    expect(weekStartOf('2026-12-13', true)).toBe('2026-12-07')    // the end of a Monday week
    expect(weekStartOf('2027-01-01', false)).toBe('2026-12-27')   // back across the year
  })
})

describe('isDay (the ?day= in the address)', () => {
  test('real days', () => {
    for (const d of ['2026-12-14', '2028-02-29', '2026-01-01']) expect(isDay(d), d).toBe(true)
  })

  test('not days: impossible dates, other shapes, nothing', () => {
    for (const d of ['2026-02-29', '2026-02-31', '2026-13-01', '2026-00-10', '2026-12-32', '2026-1-5', '14/12/2026', 'today', ''])
      expect(isDay(d), d).toBe(false)
    expect(isDay(null)).toBe(false)
  })
})

describe('range (the days on screen)', () => {
  test('a week', () => {
    expect(range('week', '2026-12-16', false)).toEqual({ start: '2026-12-13', end: '2026-12-19' })
    expect(range('week', '2026-12-16', true)).toEqual({ start: '2026-12-14', end: '2026-12-20' })
    expect(range('week', '2027-01-01', false)).toEqual({ start: '2026-12-27', end: '2027-01-02' })
  })

  test('a month, as whole weeks', () => {
    expect(range('month', '2026-12-14', false)).toEqual({ start: '2026-11-29', end: '2027-01-02' })
    expect(range('month', '2026-12-14', true)).toEqual({ start: '2026-11-30', end: '2027-01-03' })
  })

  test('February 2026 fits exactly four Sunday weeks', () => {
    expect(range('month', '2026-02-10', false)).toEqual({ start: '2026-02-01', end: '2026-02-28' })
    expect(range('month', '2026-02-10', true)).toEqual({ start: '2026-01-26', end: '2026-03-01' })
  })

  test('every month from 2026 to 2028: 4 to 6 whole weeks, from the week start, holding the whole month', () => {
    for (const mondayFirst of [false, true]) {
      for (let month = toIso(new Date(2026, 0, 1)); month < '2029-01-01'; month = addMonths(month, 1)) {
        const { start, end } = range('month', month, mondayFirst)
        const days = daysBetween(start, end)
        expect([28, 35, 42], `${month} ${mondayFirst}`).toContain(days.length)
        expect(toDate(start).getDay()).toBe(mondayFirst ? 1 : 0)
        expect(start <= month).toBe(true)
        expect(end >= addDays(addMonths(month, 1), -1)).toBe(true)
      }
    }
  })
})

describe('daysBetween', () => {
  test('both ends included, in order, across a year and a clock change', () => {
    expect(daysBetween('2026-12-30', '2027-01-02')).toEqual(['2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02'])
    expect(daysBetween('2026-03-07', '2026-03-09')).toHaveLength(3)
    expect(daysBetween('2026-12-14', '2026-12-14')).toEqual(['2026-12-14'])
    expect(daysBetween('2026-12-15', '2026-12-14')).toEqual([])
  })
})
