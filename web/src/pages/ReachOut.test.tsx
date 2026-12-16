// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { applyPrefs, DEFAULT_PREFS } from '../prefs.ts'
import { fakeApi, type FakeApi } from '../testing/fakeApi.ts'
import type { DueRow } from '../types.ts'
import ReachOut from './ReachOut.tsx'

let server: FakeApi
beforeEach(() => {
  localStorage.clear()
  applyPrefs(DEFAULT_PREFS)
  server = fakeApi().on('GET /reminders', []).on('GET /tags', []).on('GET /contacts', [])
    .on('GET /notes?limit=5', { rows: [], total: 0 }).on('GET /notes?limit=10', { rows: [], total: 0 })
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const row: DueRow = {
  id: 7, name: 'Ade Bello', kind: 'person', tags: [], photo_id: null, due: true,
  reasons: ['only in touch around Christmas and New Year: 3 of 3 days this year'], never_in_touch: false,
  days_since: 120, last_in_touch: '2026-01-01', overdue_by: 30, due_in: null, every_days: null,
  every_from: null, usual_gap: null, holiday_only: 'only in touch around Christmas and New Year: 3 of 3 days this year',
  snoozed_until: null, latest_note: null, you_start: null, who_starts: null, open_reminders: 0, summary: null,
}

function open(rows: DueRow[]) {
  server.on('GET /due?all=false', rows).on('GET /due?all=true', rows)
  render(<MemoryRouter initialEntries={['/reach-out']}><ReachOut /></MemoryRouter>)
}

test('someone only in touch around holidays: says so, as a sentence, with the nudge', async () => {
  open([row])
  expect(await screen.findByText(
    'Only in touch around Christmas and New Year: 3 of 3 days this year. Worth a message in between.')).toBeTruthy()
  expect(screen.getByText('1 person past how often you want to talk, most overdue first')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Called' })).toBeTruthy()
})

test('no interval and no usual gap: no bar to draw, and no crash', async () => {
  open([row])
  await screen.findByText(/Worth a message in between/)
  expect(screen.queryByRole('img')).toBeNull()
  expect(screen.getByText('4 months ago')).toBeTruthy()
})

test('everyone else: no holiday line', async () => {
  open([{ ...row, holiday_only: null, usual_gap: 14, reasons: ['usually every 2 weeks'] }])
  await screen.findByRole('link', { name: 'Ade Bello' })
  expect(screen.queryByText(/Worth a message in between/)).toBeNull()
  expect(screen.getByRole('img').getAttribute('aria-label')).toBe('4 months ago, against usually every 2 weeks')
})

test('?tag= (from a tag\'s page): opens on that tag', async () => {
  server.on('GET /due?all=false&tag=family', [row]).on('GET /due?all=true', [row])
    .on('GET /tags', [{ id: 1, name: 'family', every_days: null }])
  render(<MemoryRouter initialEntries={['/reach-out?tag=family']}><ReachOut /></MemoryRouter>)
  await screen.findByRole('link', { name: 'Ade Bello' })
  expect(server.calls.some((c) => c.path === '/due?all=false&tag=family')).toBe(true)
  expect((screen.getByLabelText('Tag') as HTMLSelectElement).value).toBe('family')
})
