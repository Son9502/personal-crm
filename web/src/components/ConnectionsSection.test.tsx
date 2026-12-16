// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test } from 'vitest'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import type { ContactConnections } from '../types.ts'
import ConnectionsSection from './ConnectionsSection.tsx'

let server: FakeApi
const links = (note: string | null): ContactConnections => ({
  met_through: null, introduced: [], circles: [], suggestions: [],
  links: [
    { id: 3, other: { id: 6, name: 'Dana Wu', me: false }, kind: 'friends', word: 'friends', note },
    { id: null, other: { id: 7, name: 'Eli Stone', me: false }, kind: 'family', word: 'sister', note: null },
  ],
})
beforeEach(() => {
  localStorage.clear()
  server = fakeApi().on('GET /contacts/5/connections', links('from uni')).on('GET /contacts', [])
    .on('GET /circles', []).on('GET /events', [])
})
afterEach(cleanup)

const show = () => render(<MemoryRouter><ConnectionsSection contactId={5} name="Sam Lee" isMe={false} /></MemoryRouter>)

test('Edit a link: change how they know each other and the note, in place', async () => {
  const user = userEvent.setup()
  server.on('PATCH /connections/3', { id: 3 })
  show()
  await screen.findByText('Dana Wu')
  expect(screen.getAllByRole('button', { name: 'Edit' })).toHaveLength(1)        // a Family link is edited in Family
  await user.click(screen.getByRole('button', { name: 'Edit' }))
  const form = screen.getByRole('form', { name: 'Edit the link with Dana Wu' })
  expect(form).toBeTruthy()
  const kind = screen.getByLabelText('How they know each other') as HTMLSelectElement
  const note = screen.getByLabelText('Note (empty: none)') as HTMLInputElement
  expect(kind.value).toBe('friends')
  expect(note.value).toBe('from uni')
  const save = screen.getByRole('button', { name: 'Save' }) as HTMLButtonElement
  expect(save.disabled).toBe(true)                                                // nothing changed yet
  await user.selectOptions(kind, 'work')
  await user.clear(note)
  await user.type(note, ' same team ')
  expect(save.disabled).toBe(false)
  await user.click(save)
  expect(server.calls.find((c: Call) => c.method === 'PATCH')).toMatchObject(
    { path: '/connections/3', body: { kind: 'work', note: 'same team' } })
  expect(await screen.findByText('Saved: work together with Dana Wu.')).toBeTruthy()
  expect(screen.queryByRole('form', { name: 'Edit the link with Dana Wu' })).toBeNull()
})

test('Edit a link: an emptied note clears it, a refusal is shown, Cancel closes', async () => {
  const user = userEvent.setup()
  server.on('PATCH /connections/3', { status: 400, body: { detail: 'Link not found' } })
  show()
  await user.click(await screen.findByRole('button', { name: 'Edit' }))
  await user.clear(screen.getByLabelText('Note (empty: none)'))
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('Link not found')).toBeTruthy()
  expect(server.calls.find((c: Call) => c.method === 'PATCH')?.body).toEqual({ kind: 'friends', note: '' })
  await user.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('form', { name: 'Edit the link with Dana Wu' })).toBeNull()
})
