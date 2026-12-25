import { afterAll, beforeAll, beforeEach, describe, expect, test, vi } from 'vitest'
import { applyPrefs, DEFAULT_PREFS, type Prefs } from './prefs.ts'
import { holidaySendText, localSendText, localWhen, sendTimeText, spreadOf, theirClock, utcOffset, zoneOption, zoneText } from './sendTimes.ts'

// "Here" is New York for this file, whatever zone the machine or CI is in, so "the same
// moment here" has one right answer. (Each test file runs in its own process.)
vi.stubEnv('TZ', 'America/New_York')

beforeAll(() => { vi.stubGlobal('document', { documentElement: { dataset: {} } }) })
afterAll(() => { vi.unstubAllGlobals() })
const use = (p: Partial<Prefs>) => applyPrefs({ ...DEFAULT_PREFS, ...p })
beforeEach(() => use({}))

const at = (iso: string) => new Date(iso)

describe('theirClock (the time where they are, on their page)', () => {
  test.each([
    ['Africa/Lagos', '2026-12-15T14:30:00Z', '3:30 PM'],          // UTC+1
    ['Europe/London', '2026-12-15T14:30:00Z', '2:30 PM'],         // UTC in winter
    ['Europe/London', '2026-07-15T14:30:00Z', '3:30 PM'],         // UTC+1 in summer
    ['America/New_York', '2026-12-15T14:30:00Z', '9:30 AM'],      // UTC-5 in winter
    ['America/New_York', '2026-07-15T14:30:00Z', '10:30 AM'],     // UTC-4 in summer
    ['Asia/Kolkata', '2026-12-15T14:30:00Z', '8:00 PM'],          // half-hour offset
    ['Asia/Kathmandu', '2026-12-15T14:30:00Z', '8:15 PM'],        // quarter-hour offset
    ['Pacific/Kiritimati', '2026-12-15T14:30:00Z', '4:30 AM'],    // UTC+14: already tomorrow
  ])('%s at %s', (zone, now, expected) => {
    expect(theirClock(zone, at(now))).toBe(expected)
  })

  test('midnight there reads 12:00 AM (not 24:00)', () => {
    expect(theirClock('Africa/Lagos', at('2026-12-15T23:00:00Z'))).toBe('12:00 AM')
  })

  test('in the 24-hour format from Settings', () => {
    use({ time_format: '24h' })
    expect(theirClock('Africa/Lagos', at('2026-12-15T23:00:00Z'))).toBe('00:00')
    expect(theirClock('Asia/Kolkata', at('2026-12-15T14:30:00Z'))).toBe('20:00')
  })

  test('a zone the browser does not know shows "?"', () => {
    expect(theirClock('Mars/Olympus_Mons', at('2026-12-15T14:30:00Z'))).toBe('?')
    expect(theirClock('', at('2026-12-15T14:30:00Z'))).toBe('?')
  })
})

describe('localWhen (the same moment here)', () => {
  test('their time, with its offset, shown in New York time', () => {
    expect(localWhen('2026-12-09T09:05:00+01:00')).toBe('Dec 9, 3:05 AM')
  })

  test('their tomorrow can be our today', () => {
    expect(localWhen('2026-12-10T01:00:00+01:00')).toBe('Dec 9, 7:00 PM')
  })

  test('across the clock change here (8 Mar 2026)', () => {
    expect(localWhen('2026-03-07T12:00:00+00:00')).toBe('Mar 7, 7:00 AM')   // EST
    expect(localWhen('2026-03-08T12:00:00+00:00')).toBe('Mar 8, 8:00 AM')   // EDT
  })

  test('in the date and time formats from Settings', () => {
    use({ date_format: 'dmy_text', time_format: '24h' })
    expect(localWhen('2026-12-09T09:05:00+01:00')).toBe('9 Dec, 03:05')
  })
})

describe('a draft for someone with a time zone (daily run)', () => {
  const lagos = { timezone: 'Africa/Lagos', their_time: '09:05', their_until: null, your_time: '2026-12-09T09:05:00+01:00' }

  test('at one time', () => {
    expect(localSendText(lagos)).toBe('at 9:05 AM their time (Dec 9, 3:05 AM here)')
  })

  test('spread out over a window', () => {
    expect(localSendText({ ...lagos, their_until: '09:35' }))
      .toBe('between 9:05 AM and 9:35 AM their time (from Dec 9, 3:05 AM here)')
  })
})

describe("a draft's own send time, or a holiday's", () => {
  const base = { at: '18:00', until: null, timezone: null, your_time: '2026-12-25T18:00:00-05:00', own: true }

  test('their own time, for someone without a time zone', () => {
    expect(sendTimeText(base)).toBe('at 6:00 PM')
  })

  test('for someone in London: their time, then ours', () => {
    expect(sendTimeText({ ...base, timezone: 'Europe/London', your_time: '2026-12-25T18:00:00+00:00' }))
      .toBe('at 6:00 PM their time (Dec 25, 1:00 PM here)')
  })

  test("a holiday's spread-out time, someone abroad", () => {
    expect(sendTimeText({ at: '18:00', until: '18:30', timezone: 'Europe/London', your_time: '2026-12-25T18:00:00+00:00', own: false }))
      .toBe("between 6:00 PM and 6:30 PM their time (from Dec 25, 1:00 PM here) · the holiday's time")
  })

  test("a holiday's time, someone here", () => {
    expect(sendTimeText({ ...base, own: false })).toBe("at 6:00 PM · the holiday's time")
  })
})

describe("a holiday's send time (its page)", () => {
  test('no time of its own: the daily run', () => {
    expect(holidaySendText({ send_at: null })).toBe('at your daily run time')
    expect(spreadOf({ send_at: null })).toBe(0)
  })

  test('spread over the minutes from Settings', () => {
    use({ send_spread: '30' })
    expect(spreadOf({ send_at: '18:00' })).toBe(30)
    expect(holidaySendText({ send_at: '18:00' })).toBe(
      'between 6:00 PM and 6:30 PM on the day, each person at their own minute (their time, for people with a time zone)')
  })

  test('a window that runs past midnight', () => {
    use({ send_spread: '45' })
    expect(holidaySendText({ send_at: '23:30' })).toMatch(/^between 11:30 PM and 12:15 AM on the day/)
  })

  test('"All at exactly" (New Year\'s at midnight), or no spread set', () => {
    use({ send_spread: '30' })
    expect(spreadOf({ send_at: '00:00', send_exact: true })).toBe(0)
    expect(holidaySendText({ send_at: '00:00', send_exact: true }))
      .toBe('at 12:00 AM on the day, all at once (their time, for people with a time zone)')
    use({ send_spread: '0' })
    expect(holidaySendText({ send_at: '18:00' })).toMatch(/^at 6:00 PM on the day, all at once/)
  })
})

describe('utcOffset and zoneText (zone boxes and their page)', () => {
  test.each([
    ['America/New_York', '2026-12-15T14:30:00Z', 'UTC-5'],      // winter
    ['America/New_York', '2026-07-15T14:30:00Z', 'UTC-4'],      // summer time
    ['Europe/London', '2026-12-15T14:30:00Z', 'UTC'],
    ['Europe/London', '2026-07-15T14:30:00Z', 'UTC+1'],
    ['Asia/Kolkata', '2026-12-15T14:30:00Z', 'UTC+5:30'],
    ['Asia/Kathmandu', '2026-12-15T14:30:00Z', 'UTC+5:45'],
    ['America/St_Johns', '2026-12-15T14:30:00Z', 'UTC-3:30'],
    ['Pacific/Kiritimati', '2026-12-15T14:30:00Z', 'UTC+14'],
    ['Pacific/Pago_Pago', '2026-12-15T14:30:00Z', 'UTC-11'],
  ])('%s at %s', (zone, now, expected) => {
    expect(utcOffset(zone, at(now))).toBe(expected)
  })

  test('the zone, its offset and the time there; a label in front for a box; unknown zones plain', () => {
    use({ time_format: '24h' })
    expect(zoneText('America/New_York', at('2026-07-15T21:31:00Z'))).toBe('America/New_York UTC-4 (17:31 there)')
    use({ time_format: '12h' })
    expect(zoneOption('New York (US Eastern)', 'America/New_York', at('2026-12-15T17:31:00Z')))
      .toBe('New York (US Eastern) — America/New_York UTC-5 (12:31 PM there)')
    expect(utcOffset('Mars/Base')).toBe('')
    expect(zoneText('Mars/Base')).toBe('Mars/Base')
  })
})
