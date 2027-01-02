// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { applyPrefs, DEFAULT_PREFS } from '../prefs.ts'
import { fakeApi, type FakeApi } from '../testing/fakeApi.ts'
import Events from './Events.tsx'

let server: FakeApi
beforeEach(() => {
  localStorage.clear()
  applyPrefs(DEFAULT_PREFS)
  server = fakeApi().on('GET /contacts', [])
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const row = {
  id: 3, name: 'Book club dinner', day: '2026-12-20', starts_at: '19:00', ends_at: null, upcoming: true,
  has_follow_up: false, place: 'Ramen place', notes: null, calendar_uid: null, people: 2, met: 0,
  names: ['Maya Chen', 'Priya Raman'],
}

const open = () => render(<MemoryRouter initialEntries={['/events']}><Events /></MemoryRouter>)

test('lists events with where, when and who, each linking to its page', async () => {
  server.on('GET /events', [{ ...row, faces: [{ id: 1, name: 'Maya Chen', photo_id: null }] }])
  open()
  const link = await screen.findByRole('link', { name: /Book club dinner/ })
  expect(link.getAttribute('href')).toBe('/events/3')
  expect(screen.getByText(/Ramen place/)).toBeTruthy()
})

test("a server still running older code (no faces) doesn't break the page", async () => {
  server.on('GET /events', [row])          // the "events aren't opening" bug
  open()
  expect(await screen.findByRole('link', { name: /Book club dinner/ })).toBeTruthy()
})

test("the server's error is shown instead of the list", async () => {
  server.on('GET /events', { status: 500, body: { detail: 'Database is locked' } })
  open()
  expect(await screen.findByText('Database is locked')).toBeTruthy()
})

test('an event\'s description shows on its card', async () => {
  server.on('GET /events', [{ ...row, notes: 'Bring a book you finished this month', faces: [] }, { ...row, id: 4, name: 'Picnic', notes: null, faces: [] }])
  open()
  expect(await screen.findByText('Bring a book you finished this month')).toBeTruthy()
  expect(document.querySelectorAll('.event-card-desc')).toHaveLength(1)           // none for one with no description
})

test('labels show on the cards, and Label narrows the list to one', async () => {
  const user = userEvent.setup()
  server.on('GET /events', [{ ...row, labels: ['Friends'], faces: [] },
    { ...row, id: 4, name: 'Offsite', labels: ['Work'], faces: [] }])
  open()
  await screen.findByRole('link', { name: /Book club dinner/ })
  expect([...document.querySelectorAll('.label-badge')].map((b) => b.textContent)).toEqual(['Work', 'Friends'])   // coming up: soonest first
  await user.selectOptions(screen.getByLabelText('Label'), 'Work')
  expect(screen.queryByRole('link', { name: /Book club dinner/ })).toBeNull()
  expect(screen.getByRole('link', { name: /Offsite/ })).toBeTruthy()
})
