// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { applyPrefs, DEFAULT_PREFS } from '../prefs.ts'
import { fakeApi } from '../testing/fakeApi.ts'
import type { ContactDetail, KeepInTouch as Kit } from '../types.ts'
import KeepInTouch from './KeepInTouch.tsx'

beforeEach(() => { localStorage.clear(); applyPrefs(DEFAULT_PREFS); fakeApi() })
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const base: Kit = {
  own_every_days: null, every_days: null, every_from: null, every_text: '', snoozed_until: null,
  due: false, holiday_only: null, summary: null, due_in: null,
}
const HOL = 'only in touch around Christmas and their birthday: 4 of 4 days this year'

function show(k: Partial<Kit>) {
  render(<KeepInTouch contact={{ id: 3, keep_in_touch: { ...base, ...k } } as ContactDetail} onChanged={() => {}} />)
}

test('holiday-only, not due yet: no interval, when they will be, and why', () => {
  show({ holiday_only: HOL, due_in: 31 })
  expect(screen.getByText('No interval set.')).toBeTruthy()
  expect(screen.queryByText(/well past your usual rhythm/)).toBeNull()
  expect(screen.getByText(/Only in touch around Christmas and their birthday: 4 of 4 days this year\. They're/)).toBeTruthy()
  expect(screen.getByText(/nudged once it's been 3 months/)).toBeTruthy()
})

test('holiday-only and due: the reason is in the status, not said twice', () => {
  show({ holiday_only: HOL, due: true, summary: HOL })
  expect(screen.getByText(`Due: ${HOL}.`)).toBeTruthy()
  expect(screen.queryByText(/nudged once it's been 3 months/)).toBeNull()
})

test('everyone else with no interval: the usual-rhythm line', () => {
  show({})
  expect(screen.getByText(/No interval set; reminders only if it’s well past your usual rhythm/)).toBeTruthy()
  expect(screen.queryByText(/nudged once/)).toBeNull()
})
