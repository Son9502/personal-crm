// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { applyPrefs, DEFAULT_PREFS } from '../prefs.ts'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import type { ContactDetail, HowMet } from '../types.ts'
import HowMetCard from './HowMetCard.tsx'

let server: FakeApi
let changed: ReturnType<typeof vi.fn<(m: string) => void>>
beforeEach(() => {
  localStorage.clear()
  applyPrefs(DEFAULT_PREFS)
  server = fakeApi().on('GET /contacts', [
    { id: 1, name: 'Jo Park', kind: 'person', is_me: false, archived_at: null, nickname: null },
    { id: 5, name: 'Sam Lee', kind: 'person', is_me: false, archived_at: null, nickname: null },
  ]).on('GET /events', [])
  changed = vi.fn<(m: string) => void>()
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const none: HowMet = { place: null, on: null, note: null, through: null, event: null }

function show(how_met: HowMet | null) {
  const contact = { id: 5, name: 'Sam Lee', first: 'Sam', how_met } as ContactDetail
  render(<MemoryRouter><HowMetCard contact={contact} onChanged={changed} /></MemoryRouter>)
}

test('nothing known yet: asks, and Add it opens the form', async () => {
  show(null)
  expect(screen.getByText(/Where and when did you meet Sam\?/)).toBeTruthy()
  await userEvent.setup().click(screen.getByRole('button', { name: 'Add it' }))
  expect(screen.getByLabelText('Where')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Forget it' })).toBeNull()
})

test('the whole date: Make it an event asks the server, then tells the page', async () => {
  server.on('POST /contacts/5/how-met/event', { id: 9, how_met: none })
  show({ ...none, place: 'UW', on: '2019-09-23', note: 'Bio lab' })
  expect(screen.getByText(/^You met Sam at UW on .*2019\.$/)).toBeTruthy()
  expect(screen.getByText('Bio lab')).toBeTruthy()
  await userEvent.setup().click(screen.getByRole('button', { name: 'Make it an event' }))
  expect(server.calls.some((c: Call) => c.method === 'POST' && c.path === '/contacts/5/how-met/event')).toBe(true)
  expect(changed).toHaveBeenCalledWith('Made an event of it: Met Sam.')
})

test('only a year: no event button, and says what it needs', () => {
  show({ ...none, on: '2019' })
  expect(screen.getByText('You met Sam in 2019.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Make it an event' })).toBeNull()
  expect(screen.getByText('Add the day you met to make it an event.')).toBeTruthy()
})

test('already an event: links to it instead', () => {
  show({ ...none, on: '2019-09-23', event: { id: 9, name: 'Met Sam', day: '2019-09-23', place: 'UW' } })
  expect(screen.getByRole('link', { name: 'Met Sam' }).getAttribute('href')).toBe('/events/9')
  expect(screen.queryByRole('button', { name: 'Make it an event' })).toBeNull()
})

test('Save sends everything (blanks as null); the server says why it refused', async () => {
  const user = userEvent.setup()
  server.on('PUT /contacts/5/how-met', { status: 400, body: { detail: 'When you met can’t be in the future' } })
  show({ ...none, place: 'UW', note: 'old note' })
  await user.click(screen.getByRole('button', { name: 'Change' }))
  await user.type(screen.getByLabelText('When'), '2030')
  await user.clear(screen.getByLabelText('Anything else (optional)'))
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('When you met can’t be in the future')).toBeTruthy()
  expect(changed).not.toHaveBeenCalled()
  const put = server.calls.find((c: Call) => c.method === 'PUT')
  expect(put?.body).toEqual({ place: 'UW', on: '2030', through_id: null, note: null, event_id: null })
  server.on('PUT /contacts/5/how-met', null)                  // all blank is fine too: it's cleared
  await user.clear(screen.getByLabelText('When'))
  await user.click(screen.getByRole('button', { name: 'Save' }))
  await vi.waitFor(() => expect(changed).toHaveBeenCalledWith('Saved.'))
})
