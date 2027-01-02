// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { applyPrefs, DEFAULT_PREFS } from '../prefs.ts'
import { fakeApi, type FakeApi } from '../testing/fakeApi.ts'
import type { Contact, EventDetail } from '../types.ts'
import EventPage from './Event.tsx'

const person = (id: number, name: string, tags: string[]): Contact => ({
  id, name, nickname: null, kind: 'person', handle: `+1206555010${id}`, notes: null, service: null,
  detected_service: null, send_via: 'messages', archived_at: null, timezone: null, wants_personal: 0, occasions: 0,
  last_contact: null, tags, recent_messages: 0, other_handles: [], first_name: null, last_name: null, first: null,
  last: null, is_me: false, photo_id: null, photo_source: null,
})

const ev: EventDetail = {
  id: 3, name: 'Tech Conf', day: '2026-12-05', starts_at: null, ends_at: null, upcoming: false, follow_up: null,
  follow_up_on: '2026-12-06', place: null, notes: null, calendar_uid: null, created_at: '2026-12-01 10:00:00',
  labels: ['Work'],
  people: [
    { id: 1, name: 'Sam Lee', met: 0, note: null, is_me: 0, outbox_id: null, status: null },
    { id: 2, name: 'Ana Diaz', met: 1, note: null, is_me: 0, outbox_id: null, status: null },
  ],
}

let server: FakeApi
beforeEach(() => {
  localStorage.clear()
  applyPrefs(DEFAULT_PREFS)
  server = fakeApi()
    .on('GET /events/3', ev)
    .on('GET /contacts', [person(1, 'Sam Lee', []), person(2, 'Ana Diaz', []), person(4, 'Kim Park', ['Book club']),
      person(5, 'Jo Ray', ['Book club']), person(6, 'Lu Chen', ['work'])])
    .on('GET /tags', [{ name: 'Book club' }, { name: 'work' }])
    .on('GET /events/labels', [{ name: 'Work', events: 2 }, { name: 'Family', events: 1 }])
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const open = () => render(<MemoryRouter initialEntries={['/events/3']}>
  <Routes><Route path="/events/:id" element={<EventPage />} /></Routes></MemoryRouter>)

test('its labels show under the name', async () => {
  open()
  const labels = await screen.findByLabelText('Labels')
  expect(within(labels).getByText('Work')).toBeTruthy()
})

test('Add people: pick a tag and select everyone with it', async () => {
  const user = userEvent.setup()
  server.on('POST /events/3/people', { added: 2 })
  open()
  await user.click(await screen.findByRole('button', { name: 'Add people' }))
  await user.selectOptions(screen.getByLabelText('Tag'), 'Book club')
  await user.click(screen.getByRole('button', { name: 'Select everyone tagged Book club' }))
  await user.click(screen.getByRole('button', { name: 'Add 2' }))
  const sent = server.calls.find((c) => c.method === 'POST' && c.path === '/events/3/people')
  expect(sent?.body).toEqual({ contact_ids: [4, 5], met: false })
})

test('Tag everyone gives them a tag (named after the event to start), or only who you met', async () => {
  const user = userEvent.setup()
  server.on('POST /events/3/tag', { tagged: 1, already: 0, added: 0 })
  open()
  await user.click(await screen.findByRole('button', { name: 'Tag everyone' }))
  const box = screen.getByLabelText('Tag') as HTMLInputElement
  expect(box.value).toBe('Tech Conf')
  expect(screen.getByRole('button', { name: 'Tag 2 people' })).toBeTruthy()
  await user.click(screen.getByLabelText('Only the people I met here'))
  await user.clear(box)
  await user.type(box, 'Met at Tech Conf')
  await user.click(screen.getByRole('button', { name: 'Tag 1 person' }))
  const sent = server.calls.find((c) => c.path === '/events/3/tag')
  expect(sent?.body).toEqual({ tag: 'Met at Tech Conf', met_only: true })
  expect(await screen.findByText('Tagged 1 Met at Tech Conf.')).toBeTruthy()
})

test('Edit: labels picked from the ones on other events, saved with the rest', async () => {
  const user = userEvent.setup()
  server.on('PATCH /events/3', ev)
  open()
  await user.click(await screen.findByRole('button', { name: 'Edit' }))
  await user.click(await screen.findByRole('button', { name: '+ Family' }))
  await user.click(screen.getByRole('button', { name: 'Save' }))
  const sent = server.calls.find((c) => c.method === 'PATCH')
  expect(sent?.body).toMatchObject({ labels: ['Work', 'Family'] })
})
