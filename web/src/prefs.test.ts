import { afterAll, beforeAll, beforeEach, describe, expect, test, vi } from 'vitest'
import { addMinutes, applyPrefs, DEFAULT_PREFS, fmtClock, fmtDateTime, fmtDay, fmtUtcDay, type Prefs } from './prefs.ts'

// applyPrefs also styles the page; there is no page under Node, so give it a stand-in.
beforeAll(() => { vi.stubGlobal('document', { documentElement: { dataset: {} } }) })
afterAll(() => { vi.unstubAllGlobals() })

const use = (p: Partial<Prefs>) => applyPrefs({ ...DEFAULT_PREFS, ...p })
beforeEach(() => use({}))

describe('fmtDay', () => {
  test.each([
    ['mdy_text', 'Dec 2, 2026', 'Dec 2'],
    ['dmy_text', '2 Dec 2026', '2 Dec'],
    ['iso', '2026-12-02', '12-02'],
    ['mdy', '12/02/2026', '12/02'],
    ['dmy', '02/12/2026', '02/12'],
  ])('%s', (format, withYear, withoutYear) => {
    use({ date_format: format })
    expect(fmtDay('2026-12-02')).toBe(withYear)
    expect(fmtDay('2026-12-02', false)).toBe(withoutYear)
  })

  test('a day without a year (MM-DD), a timestamp, nothing, and nonsense', () => {
    expect(fmtDay('03-14')).toBe('Mar 14')
    expect(fmtDay('2026-12-02 16:52:10')).toBe('Dec 2, 2026')
    expect(fmtDay(null)).toBe('never')
    expect(fmtDay('', true, '—')).toBe('—')
    expect(fmtDay('soon')).toBe('soon')
  })
})

describe('fmtClock and addMinutes', () => {
  test('12-hour clock: midnight and noon', () => {
    expect(fmtClock('00:00')).toBe('12:00 AM')
    expect(fmtClock('09:05')).toBe('9:05 AM')
    expect(fmtClock('12:30')).toBe('12:30 PM')
    expect(fmtClock('18:00')).toBe('6:00 PM')
  })

  test('24-hour clock', () => {
    use({ time_format: '24h' })
    expect(fmtClock('9:5')).toBe('09:05')
    expect(fmtClock('18:00')).toBe('18:00')
  })

  test('adding minutes rolls over the hour and past midnight', () => {
    expect(addMinutes('09:05', 30)).toBe('09:35')
    expect(addMinutes('09:45', 30)).toBe('10:15')
    expect(addMinutes('23:50', 30)).toBe('00:20')
  })
})

describe('server timestamps (UTC) shown in local time', () => {
  // Built from a local time, so these hold in any time zone.
  const localNoon = new Date(2026, 11, 2, 12, 5).toISOString()      // e.g. 2026-12-02T20:05:00.000Z
  const serverStyle = localNoon.slice(0, 19).replace('T', ' ')       // "2026-12-02 20:05:00", no zone

  test('a timestamp without a zone is UTC, same as one with Z', () => {
    expect(fmtDateTime(serverStyle)).toBe('Dec 2, 2026, 12:05 PM')
    expect(fmtDateTime(localNoon)).toBe('Dec 2, 2026, 12:05 PM')
  })

  test('late at night stays on the local day', () => {
    const lateNight = new Date(2026, 11, 2, 23, 59).toISOString()
    expect(fmtUtcDay(lateNight)).toBe('Dec 2, 2026')
    expect(fmtDateTime(lateNight)).toBe('Dec 2, 2026, 11:59 PM')
  })

  test('a plain day is not shifted, and empty or bad values pass through', () => {
    expect(fmtUtcDay('2026-12-02')).toBe('Dec 2, 2026')
    expect(fmtDateTime(null)).toBe('never')
    expect(fmtDateTime('garbage')).toBe('garbage')
  })
})
