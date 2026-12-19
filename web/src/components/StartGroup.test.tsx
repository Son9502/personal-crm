// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import type { Chat } from '../types.ts'
import StartGroup, { type CircleGroupChat } from './StartGroup.tsx'

let server: FakeApi
let closed: ReturnType<typeof vi.fn<() => void>>
const chat = (over: Partial<Chat> = {}): Chat => ({ id: 'any;+;chat222', group: true, name: 'Lifting', named: true,
  members: ['Cy', 'Di'], handles: ['+12065550103', '+12065550104'], last: '2026-12-01T18:00:00Z', contact: null, ...over })
const reply = (chats: Chat[], problems: string[] = []): CircleGroupChat => ({
  circle: { id: 4, name: 'Gym' },
  people: [{ id: 1, name: 'Cy Park', handle: '+12065550103' }, { id: 2, name: 'Di Lee', handle: 'di@example.com' }],
  link: 'sms://open?addresses=+12065550103,di@example.com', chats, problems,
})
beforeEach(() => { localStorage.clear(); server = fakeApi(); closed = vi.fn<() => void>() })
afterEach(cleanup)

function show() {
  render(<MemoryRouter initialEntries={['/connections']}><Routes>
    <Route path="/connections" element={<StartGroup circleId={4} onClose={closed} />} />
    <Route path="/contacts/:id" element={<p>Contact page</p>} />
  </Routes></MemoryRouter>)
}

test('no group yet: Open in Messages has them filled in, and Check again finds the new one', async () => {
  const user = userEvent.setup()
  server.on('GET /circles/4/group-chat', reply([]))
  show()
  const open = await screen.findByRole('link', { name: 'Open in Messages' })
  expect(open.getAttribute('href')).toBe('sms://open?addresses=+12065550103,di@example.com')
  expect(screen.getByText(/Start one with Cy, Di: Messages opens with them filled in/)).toBeTruthy()
  expect(screen.queryByText(/already have/)).toBeNull()
  open.addEventListener('click', (e) => e.preventDefault())       // jsdom can't open Messages
  await user.click(open)
  expect(screen.getByText(/Sent it\?/)).toBeTruthy()
  server.on('GET /circles/4/group-chat', reply([chat()]))
  await user.click(screen.getByRole('button', { name: 'Check again' }))
  expect(await screen.findByText('You already have a group with exactly them:')).toBeTruthy()
  expect(screen.getByText(/Or start a new one/)).toBeTruthy()
  expect(server.calls.filter((c: Call) => c.method !== 'GET')).toEqual([])    // nothing sent or made
})

test('a group you have: Add it to Carmen makes it a contact under its name and opens it', async () => {
  const user = userEvent.setup()
  server.on('GET /circles/4/group-chat', reply([chat()])).on('POST /contacts', { id: 31 })
  show()
  await user.click(await screen.findByRole('button', { name: 'Add it to Carmen' }))
  expect(server.calls.find((c: Call) => c.method === 'POST')).toMatchObject(
    { path: '/contacts', body: { name: 'Lifting', handle: 'any;+;chat222', kind: 'group' } })
  expect(await screen.findByText('Contact page')).toBeTruthy()
})

test('an unnamed group takes the circle\'s name; one already added is a link; Close', async () => {
  const user = userEvent.setup()
  server.on('GET /circles/4/group-chat', reply([chat({ named: false, name: 'Cy, Di' }),
    chat({ id: 'any;+;chat9', name: 'Old', contact: { id: 7, name: 'Gym chat' } })], ['ids come from Messages\' database']))
    .on('POST /contacts', { id: 32 })
  show()
  expect((await screen.findByRole('link', { name: 'Open Gym chat' })).getAttribute('href')).toBe('/contacts/7')
  expect(screen.getByText('You already have groups with exactly them:')).toBeTruthy()
  expect(screen.getByText('ids come from Messages\' database')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Add it to Carmen' }))
  expect(server.calls.find((c: Call) => c.method === 'POST')?.body).toMatchObject({ name: 'Gym' })
})

test('the server\'s refusal is shown, and Close closes', async () => {
  const user = userEvent.setup()
  server.on('GET /circles/4/group-chat', { status: 400, body: { detail: 'A group chat needs at least two people: Gym has 1' } })
  show()
  expect(await screen.findByText('A group chat needs at least two people: Gym has 1')).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Open in Messages' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Close' }))
  expect(closed).toHaveBeenCalled()
})
