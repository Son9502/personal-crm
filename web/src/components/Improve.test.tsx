// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { StatusContext } from '../status.ts'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import type { SendStatus } from '../types.ts'
import Improve, { type ImproveResult } from './Improve.tsx'

let server: FakeApi
let used: ReturnType<typeof vi.fn<(t: string) => Promise<boolean> | void>>
let closed: ReturnType<typeof vi.fn<() => void>>
const result = (over: Partial<ImproveResult>): ImproveResult =>
  ({ mode: 'fix', model: 'llama3.2:3b', suggestions: [], unchanged: false, ...over })
beforeEach(() => { localStorage.clear(); server = fakeApi(); used = vi.fn(); closed = vi.fn<() => void>() })
afterEach(cleanup)

function show(props: { text: string; outboxId?: number; contactId?: number }, status: Partial<SendStatus> = { llm: true }) {
  render(<MemoryRouter><StatusContext.Provider value={{ paused: false, dry_run: false, ...status }}>
    <Improve {...props} onUse={used} onClose={closed} />
  </StatusContext.Provider></MemoryRouter>)
}

test('Fix typos on a draft: the changes highlighted, Use this puts it in place and closes', async () => {
  const user = userEvent.setup()
  server.on('POST /outbox/12/improve', result({ suggestions: [{ text: 'hope it\'s a great one', used: [] }] }))
  show({ text: 'hope its a grate one', outboxId: 12 })
  await user.click(screen.getByRole('button', { name: 'Fix typos' }))
  const fix = await screen.findByLabelText('Suggested fix')
  expect([...fix.querySelectorAll('del')].map((e) => e.textContent)).toEqual(['its ', 'grate '])
  expect([...fix.querySelectorAll('ins')].map((e) => e.textContent)).toEqual(['it\'s ', 'great '])
  expect(server.calls.find((c: Call) => c.method === 'POST')?.body).toEqual({ mode: 'fix' })
  expect(screen.getByText(/From llama3.2:3b, on this Mac/)).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Use this' }))
  expect(used).toHaveBeenCalledWith('hope it\'s a great one')
  expect(closed).toHaveBeenCalled()
})

test('nothing to fix, or nothing worth showing, says so; Keep mine closes', async () => {
  const user = userEvent.setup()
  server.on('POST /outbox/12/improve', result({ unchanged: true }))
  show({ text: 'see u fri', outboxId: 12 })
  await user.click(screen.getByRole('button', { name: 'Fix typos' }))
  expect(await screen.findByText('No typos found.')).toBeTruthy()
  server.on('POST /outbox/12/improve', result({ mode: 'shorter' }))
  await user.click(screen.getByRole('button', { name: 'Shorter' }))
  expect(await screen.findByText(/Nothing worth showing this time/)).toBeTruthy()
  server.on('POST /outbox/12/improve', result({ suggestions: [{ text: 'see u Fri', used: [] }] }))
  await user.click(screen.getByRole('button', { name: 'Fix typos' }))
  await user.click(await screen.findByRole('button', { name: 'Keep mine' }))
  expect(closed).toHaveBeenCalled()
  expect(used).not.toHaveBeenCalled()
})

test('Personalize while writing: sends the text and who it\'s for, shows what each one used', async () => {
  const user = userEvent.setup()
  server.on('POST /improve', result({ mode: 'personal', suggestions: [
    { text: 'Merry Christmas, Maya! Hugs to Sam and Ava.', used: [{ key: 'partner', label: 'partner Sam' }, { key: 'kids', label: 'kids\' names' }] },
    { text: 'Merry Christmas, Maya! How was the climbing trip?', used: [{ key: 'reminder', label: 'a reminder' }] },
  ] }))
  show({ text: 'Merry Christmas, Maya!', contactId: 5 })
  await user.click(screen.getByRole('button', { name: 'Personalize' }))
  expect(await screen.findByText('Used: partner Sam, kids\' names')).toBeTruthy()
  expect(screen.getByText('Used: a reminder')).toBeTruthy()
  expect(server.calls.find((c: Call) => c.method === 'POST')).toMatchObject(
    { path: '/improve', body: { mode: 'personal', text: 'Merry Christmas, Maya!', contact_id: 5 } })
  expect(screen.queryByRole('button', { name: 'Keep mine' })).toBeNull()      // only for fixes
  expect(screen.getByText(/From llama3.2:3b, on this Mac\. Read it/)).toBeTruthy()   // no style line
  await user.click(screen.getAllByRole('button', { name: 'Use this' })[1])
  expect(used).toHaveBeenCalledWith('Merry Christmas, Maya! How was the climbing trip?')
})

test('a failed save keeps the suggestions open; the server\'s refusal is shown', async () => {
  const user = userEvent.setup()
  used.mockResolvedValue(false)
  server.on('POST /outbox/12/improve', result({ mode: 'warmer', suggestions: [{ text: 'Hi Maya ❤️', used: [] }] }))
  show({ text: 'Hi Maya', outboxId: 12 })
  await user.click(screen.getByRole('button', { name: 'Warmer' }))
  await user.click(await screen.findByRole('button', { name: 'Use this' }))
  expect(closed).not.toHaveBeenCalled()
  server.on('POST /outbox/12/improve', { status: 400, body: { detail: 'Couldn\'t reach Ollama at http://127.0.0.1:11434: is it running?' } })
  await user.click(screen.getByRole('button', { name: '3 versions' }))
  expect(await screen.findByText(/Couldn't reach Ollama/)).toBeTruthy()
})

test('without Ollama it says how to set it up (or that the demo has none), and asks nothing', async () => {
  show({ text: 'Hi', outboxId: 12 }, { llm: false })
  expect(screen.getByRole('link', { name: 'How to set it up' }).getAttribute('href')).toBe('/help?section=improve')
  expect(screen.queryByRole('button', { name: 'Fix typos' })).toBeNull()
  cleanup()
  show({ text: 'Hi', outboxId: 12 }, { llm: false, demo: true })
  expect(screen.getByText(/The demo has no Ollama/)).toBeTruthy()
  expect(server.calls).toEqual([])
})

test('with Match my style it says how many of your messages it was shown', async () => {
  const user = userEvent.setup()
  server.on('POST /outbox/12/improve', result({ mode: 'versions', style: 5,
    suggestions: [{ text: 'merry xmas maya!! 🎄', used: [] }] }))
  show({ text: 'Merry Christmas, Maya!', outboxId: 12 })
  await user.click(screen.getByRole('button', { name: '3 versions' }))
  expect(await screen.findByText(/matching your style from 5 of your sent messages\./)).toBeTruthy()
})
