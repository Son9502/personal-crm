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
  const c = (id: number, name: string) => ({ id, name, first: null, kind: 'person', is_me: false, archived_at: null,
    nickname: null, handle: `+1206555010${id}`, other_handles: [], notes: null, tags: [], last_contact: null })
  server = fakeApi().on('GET /contacts', [c(1, 'Jo Park'), c(5, 'Sam Lee'), c(6, 'Dana Wu'), c(7, 'Eli Stone')])
    .on('GET /events', [])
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

test('the whole date: Make it an event asks for a name and a description, then makes it', async () => {
  const user = userEvent.setup()
  server.on('POST /contacts/5/how-met/event', { id: 9, how_met: none })
  show({ ...none, place: 'UW', on: '2019-09-23', note: 'Bio lab', through: { id: 1, name: 'Jo Park' } })
  expect(screen.getByText(/^You met Sam at UW on .*2019, through Jo Park\.$/)).toBeTruthy()
  expect(screen.getByText('Bio lab')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Make it an event' }))
  expect(server.calls.some((c: Call) => c.method === 'POST')).toBe(false)          // nothing made yet
  expect(screen.getByText(/at UW, with Sam marked as met there and Jo Park there too/)).toBeTruthy()
  const name = screen.getByLabelText('Event name') as HTMLInputElement
  expect(name.value).toBe('')                                                      // no "Met Sam" for you
  expect((screen.getByLabelText('Description (optional)') as HTMLTextAreaElement).value).toBe('Bio lab')
  const make = screen.getByRole('button', { name: 'Make the event' }) as HTMLButtonElement
  expect(make.disabled).toBe(true)                                                 // needs a name
  await user.type(name, '  Orientation week ')
  await user.clear(screen.getByLabelText('Description (optional)'))
  await user.type(screen.getByLabelText('Description (optional)'), 'Same dorm floor')
  await user.click(make)
  expect(server.calls.find((c: Call) => c.method === 'POST')).toMatchObject(
    { path: '/contacts/5/how-met/event', body: { name: 'Orientation week', description: 'Same dorm floor' } })
  expect(changed).toHaveBeenCalledWith('Made an event of it: Orientation week.')
})

test('Make it an event: an empty description is sent as none, the server\'s refusal is shown, Cancel goes back', async () => {
  const user = userEvent.setup()
  server.on('POST /contacts/5/how-met/event', { status: 400, body: { detail: 'How you met is already linked to an event' } })
  show({ ...none, on: '2019-09-23' })
  await user.click(screen.getByRole('button', { name: 'Make it an event' }))
  await user.type(screen.getByLabelText('Event name'), 'Party')
  await user.click(screen.getByRole('button', { name: 'Make the event' }))
  expect(await screen.findByText('How you met is already linked to an event')).toBeTruthy()
  expect(server.calls.find((c: Call) => c.method === 'POST')?.body).toEqual({ name: 'Party', description: null, people: [] })
  expect(changed).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.getByRole('button', { name: 'Make it an event' })).toBeTruthy()
})

test('only a year: no event button, and says what it needs', () => {
  show({ ...none, on: '2019' })
  expect(screen.getByText('You met Sam in 2019.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Make it an event' })).toBeNull()
  expect(screen.getByText('Add the day you met to make it an event.')).toBeTruthy()
})

test('already an event: links to it instead', () => {
  show({ ...none, on: '2019-09-23', event: { id: 9, name: 'Orientation week', day: '2019-09-23', place: 'UW' } })
  expect(screen.getByRole('link', { name: 'Orientation week' }).getAttribute('href')).toBe('/events/9')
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

test('Make it an event: people the description mentions are offered, and only the ones you add are sent', async () => {
  const user = userEvent.setup()
  server.on('POST /contacts/5/how-met/event', { id: 9, how_met: none })
  show({ ...none, on: '2019-09-23', through: { id: 1, name: 'Jo Park' } })
  await user.click(screen.getByRole('button', { name: 'Make it an event' }))
  await user.type(screen.getByLabelText('Event name'), 'Party')
  await user.type(screen.getByLabelText('Description (optional)'), 'Jo Park hosted; Dana and Eli came')
  const offered = await screen.findByRole('group', { name: 'Mentioned in the description' })
  expect([...offered.querySelectorAll('button')].map((b) => b.textContent)).toEqual(['+ Dana Wu', '+ Eli Stone'])  // not Jo: on it anyway
  await user.click(screen.getByRole('button', { name: '+ Dana Wu' }))
  expect(screen.getByText(/Also there:/).textContent).toContain('Dana Wu')
  expect(screen.queryByRole('button', { name: '+ Dana Wu' })).toBeNull()
  expect(screen.getByText('Who else was there (1)')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Make the event' }))
  expect(server.calls.find((x: Call) => x.method === 'POST')?.body).toEqual(
    { name: 'Party', description: 'Jo Park hosted; Dana and Eli came', people: [6] })     // Eli was only mentioned
})
