// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test } from 'vitest'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import MessagesSection from './MessagesSection.tsx'

let server: FakeApi
beforeEach(() => {
  localStorage.clear()
  server = fakeApi()
    .on('GET /messages?holiday=10', [])
    .on('GET /tags', [{ id: 1, name: 'family' }, { id: 2, name: 'coworkers' }])
})
afterEach(cleanup)

const show = () => render(<MemoryRouter>
  <MessagesSection holiday={{ id: 10, name: 'Christmas' }} allowImport />
</MemoryRouter>)

test('on a holiday: Import several goes to the pool, or to a tag’s own messages', async () => {
  const user = userEvent.setup()
  server.on('POST /messages/import', { holiday: 'Christmas', tag: null, added: [{ id: 1 }], skipped: 0, stale_drafts: [] })
  show()
  await user.click(await screen.findByRole('button', { name: 'Import several' }))
  const forWho = screen.getByLabelText('For') as HTMLSelectElement
  expect(screen.queryByLabelText('Holiday')).toBeNull()              // the holiday is fixed here
  await screen.findByRole('option', { name: 'Everyone with family' })
  expect([...forWho.options].map((o) => o.text)).toEqual(['The pool (anyone)', 'Everyone with family', 'Everyone with coworkers'])
  await user.type(screen.getByRole('textbox'), 'Merry Christmas, {{first}!')
  await user.click(screen.getByRole('button', { name: 'Import' }))
  expect(server.calls.find((c: Call) => c.method === 'POST')?.body).toEqual(
    { holiday: 'Christmas', text: 'Merry Christmas, {first}!' })                         // no tag: the pool
  expect(await screen.findByText('Added 1 pool message(s).')).toBeTruthy()

  server.on('POST /messages/import', { holiday: 'Christmas', tag: 'family', added: [{ id: 2 }, { id: 3 }], skipped: 0,
    stale_drafts: [] })
  await user.click(screen.getByRole('button', { name: 'Import several' }))
  await screen.findByRole('option', { name: 'Everyone with family' })
  await user.selectOptions(screen.getByLabelText('For'), 'family')
  expect(screen.getByText(/They become family’s messages for Christmas/)).toBeTruthy()
  await user.type(screen.getByRole('textbox'), 'One\nTwo')
  await user.click(screen.getByRole('button', { name: 'Import' }))
  expect(server.calls.filter((c: Call) => c.method === 'POST').at(-1)?.body).toEqual(
    { holiday: 'Christmas', text: 'One\nTwo', tag: 'family' })
  expect(await screen.findByText('Added 2 family message(s) for Christmas.')).toBeTruthy()
})
