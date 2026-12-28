// @vitest-environment jsdom
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useEffect } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { AskPerson, AskReply } from '../ask.ts'
import { StatusContext } from '../status.ts'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import type { SendStatus } from '../types.ts'
import Ask from './Ask.tsx'

let server: FakeApi
beforeEach(() => {
  server = fakeApi()
    .on('GET /ask/starters', { starters: ['2 people are due: who first?', 'Who haven’t I talked to in three months?'], about: null })
    .on('GET /contacts', [{ id: 4, name: 'Maya Chen', nickname: 'May', kind: 'person', archived_at: null }])
    .on('GET /tags', [{ name: 'family' }])
    .on('GET /ask/feedback', [])
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

let where = ''
function Where() {
  const l = useLocation()
  useEffect(() => { where = l.pathname + l.search })
  return null
}

function open(status: Partial<SendStatus> = { ask: true, ask_model: 'qwen3:8b' }, at = '/ask') {
  render(<StatusContext.Provider value={{ paused: false, dry_run: false, ...status }}>
    <MemoryRouter initialEntries={[at]}><Routes><Route path="/ask" element={<><Ask /><Where /></>} /></Routes></MemoryRouter>
  </StatusContext.Provider>)
}

const priya: AskPerson = {
  id: 3, name: 'Priya Raman', first: 'Priya', kind: 'person', photo_id: null, due: 'every 30 days, 40 days since',
  days_since: 40, never_in_touch: false, last_in_touch: '2026-11-16', occasion: null, drafts: 1,
}
const reply = (answer: string, extra: Partial<AskReply> = {}): AskReply => ({
  answer, model: 'qwen3:8b', about: null, people: [priya],
  looked_up: [{ tool: 'who_to_reach_out_to', args: {}, label: 'Checked who’s due', result: 'Priya Raman: due, 40 days since' }],
  follow_ups: ['How did I meet Priya?', 'What’s coming up this week?'], ...extra,
})
const stream = (r: AskReply) => ({ ndjson: [
  { type: 'step', label: 'Reading your question', done: false },
  { type: 'step', label: 'Checked who’s due', done: true },
  { type: 'answer', ...r },
] })
const posts = () => server.calls.filter((c: Call) => c.method === 'POST')

test('asks, then shows the answer, the people with why and one next step, and what it saw', async () => {
  const user = userEvent.setup()
  server.on('POST /ask/stream', stream(reply('Reach out to Priya: 40 days.')))
  open()
  expect(screen.getByText('On this Mac · qwen3:8b')).toBeTruthy()
  const ask = screen.getByRole('button', { name: 'Ask' }) as HTMLButtonElement
  expect(ask.disabled).toBe(true)                                   // nothing typed
  await user.type(screen.getByLabelText('Ask Carmen'), 'who is due?')
  await user.click(ask)
  expect(posts().at(-1)).toMatchObject({ path: '/ask/stream', body: { question: 'who is due?', history: [], about: null } })

  const turn = (await screen.findByText('Reach out to Priya: 40 days.')).closest('article') as HTMLElement
  expect(screen.getByText('who is due?').className).toBe('ask-q')
  const row = within(within(turn).getByLabelText('People in the answer')).getByRole('listitem')
  expect(within(row).getByRole('link', { name: 'Priya Raman' }).getAttribute('href')).toBe('/contacts/3')
  expect(within(row).getByText('Due · 40 days')).toBeTruthy()
  expect(within(row).getByText(/Every 30 days, 40 days since/)).toBeTruthy()
  expect(within(row).getByRole('link', { name: 'Review draft' }).getAttribute('href')).toBe('/contacts/3')
  expect(within(turn).getByText(/qwen3:8b on this Mac · It can be wrong/)).toBeTruthy()

  expect(within(turn).queryByText('Priya Raman: due, 40 days since')).toBeNull()
  await user.click(within(turn).getByRole('button', { name: 'Show what it saw' }))
  expect(within(turn).getByText('Priya Raman: due, 40 days since')).toBeTruthy()
  await user.click(within(turn).getByRole('button', { name: 'Hide what it saw' }))
  expect(within(turn).queryByText('Priya Raman: due, 40 days since')).toBeNull()
  expect((screen.getByLabelText('Ask a follow-up') as HTMLInputElement).value).toBe('')   // cleared

  // A follow-up chip asks it, with the conversation so far.
  server.on('POST /ask/stream', stream(reply('At the climbing gym.', { people: [], looked_up: [], follow_ups: [] })))
  await user.click(within(within(turn).getByLabelText('Ask next')).getByRole('button', { name: 'How did I meet Priya?' }))
  expect(await screen.findByText('At the climbing gym.')).toBeTruthy()
  expect(posts().at(-1)?.body).toEqual({
    question: 'How did I meet Priya?', about: null,
    history: [{ question: 'who is due?', answer: 'Reach out to Priya: 40 days.' }],
  })
  expect(screen.getByText('It didn’t need to look anything up.')).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Start over' }))
  expect(screen.queryByText('At the climbing gym.')).toBeNull()
  expect(screen.getByLabelText('Ask Carmen')).toBeTruthy()
})

test('a question about Carmen: commands to copy and where to read more, no people', async () => {
  const user = userEvent.setup()
  const writeText = vi.fn(async () => {})
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
  server.on('POST /ask/stream', stream(reply('Put CRM_PAUSE=1 in .env. To check: crm settings.', {
    people: [], follow_ups: [],
    looked_up: [{ tool: 'how_to', args: { topic: 'pause' }, label: 'Read Help: Pausing all sending', result: 'Pausing…' }],
    commands: ['crm settings'],
    links: [{ label: 'Help → When something goes wrong', to: '/help?section=trouble' }, { label: 'Report', to: '/report' }],
  })))
  open()
  await user.type(screen.getByLabelText('Ask Carmen'), 'how do I pause sending?{Enter}')
  const turn = (await screen.findByText(/Put CRM_PAUSE=1/)).closest('article') as HTMLElement
  const cmds = within(turn).getByLabelText('Commands')
  expect(within(cmds).getByText('crm settings').tagName).toBe('CODE')
  await user.click(within(cmds).getByRole('button', { name: 'Copy crm settings' }))
  expect(writeText).toHaveBeenCalledWith('crm settings')
  const more = within(turn).getByLabelText('Read more')
  expect(within(more).getAllByRole('link').map((a) => [a.textContent, a.getAttribute('href')])).toEqual([
    ['Help → When something goes wrong →', '/help?section=trouble'], ['Report →', '/report']])
  expect(within(turn).queryByLabelText('People in the answer')).toBeNull()
  expect(within(turn).queryByLabelText('Ask next')).toBeNull()
})

test('an answer from an older server (no links or commands) still shows', async () => {
  const user = userEvent.setup()
  const old = reply('Priya.') as Partial<AskReply>
  delete old.links; delete old.commands
  server.on('POST /ask/stream', { ndjson: [{ type: 'answer', ...old }] })
  open()
  await user.type(screen.getByLabelText('Ask Carmen'), 'who?{Enter}')
  expect(await screen.findByText('Priya.')).toBeTruthy()
  expect(screen.queryByLabelText('Commands')).toBeNull()
})

test('shows each step while it works', async () => {
  const user = userEvent.setup()
  let feed!: ReadableStreamDefaultController<Uint8Array>
  const line = (e: unknown) => feed.enqueue(new TextEncoder().encode(JSON.stringify(e) + '\n'))
  server.on('POST /ask/stream', () => new Response(new ReadableStream({ start(c) { feed = c } }),
    { headers: { 'Content-Type': 'application/x-ndjson' } }))
  open()
  await user.type(screen.getByLabelText('Ask Carmen'), 'who is due?{Enter}')
  const working = await screen.findByRole('status', { name: 'Working on it' })
  line({ type: 'step', label: 'Read your question', done: true })
  line({ type: 'step', label: 'Checking who’s due', done: false })
  await waitFor(() => expect(within(working).getAllByRole('listitem').map((li) => [li.textContent, li.className]))
    .toEqual([['Read your question', 'done'], ['Checking who’s due…', 'now']]))
  line({ type: 'step', label: 'Checked who’s due', done: true })
  line({ type: 'answer', ...reply('Priya.') })
  feed.close()
  expect(await screen.findByText('Priya.')).toBeTruthy()
  expect(screen.queryByRole('status', { name: 'Working on it' })).toBeNull()
})

test('starters come from today and ask straight away; an error says why', async () => {
  const user = userEvent.setup()
  server.on('POST /ask/stream', { status: 400, body: { detail: 'Couldn’t reach Ollama at http://127.0.0.1:11434: is it running?' } })
  open()
  const starters = screen.getByLabelText('Try asking')
  expect(within(starters).getByText('For today')).toBeTruthy()
  await waitFor(() => expect(within(starters).getAllByRole('button').map((b) => b.textContent))
    .toEqual(['2 people are due: who first?', 'Who haven’t I talked to in three months?']))
  await user.click(within(starters).getByRole('button', { name: '2 people are due: who first?' }))
  expect(posts().at(-1)?.body).toMatchObject({ question: '2 people are due: who first?' })
  expect(await screen.findByText(/Couldn’t reach Ollama/)).toBeTruthy()
})

test('an error part-way through the stream is shown', async () => {
  const user = userEvent.setup()
  server.on('POST /ask/stream', { ndjson: [{ type: 'step', label: 'Reading your question', done: false },
    { type: 'error', detail: 'Ollama stopped answering' }] })
  open()
  await user.type(screen.getByLabelText('Ask Carmen'), 'who is due?{Enter}')
  expect(await screen.findByText('Ollama stopped answering')).toBeTruthy()
})

test('copy, and “Not right?” is saved on this Mac and listed', async () => {
  const user = userEvent.setup()
  const writeText = vi.fn(async () => {})
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
  server.on('POST /ask/stream', stream(reply('Reach out to Priya.')))
  server.on('POST /ask/feedback', { id: 1 })
  open()
  await user.type(screen.getByLabelText('Ask Carmen'), 'who is due?{Enter}')
  const turn = (await screen.findByText('Reach out to Priya.')).closest('article') as HTMLElement
  await user.click(within(turn).getByRole('button', { name: 'Copy' }))
  expect(writeText).toHaveBeenCalledWith('Reach out to Priya.')
  expect(within(turn).getByRole('button', { name: 'Copied' })).toBeTruthy()

  server.on('GET /ask/feedback', [{ id: 1, question: 'who is due?', answer: 'Reach out to Priya.', model: 'qwen3:8b',
    note: 'Ben is due too', created_at: '2026-12-26T10:00:00' }])
  await user.click(within(turn).getByRole('button', { name: 'Not right?' }))
  await user.type(within(turn).getByLabelText('What was wrong? (optional)'), 'Ben is due too')
  await user.click(within(turn).getByRole('button', { name: 'Save' }))
  expect(await within(turn).findByText('Saved on this Mac')).toBeTruthy()
  expect(posts().at(-1)).toMatchObject({ path: '/ask/feedback', body: {
    question: 'who is due?', answer: 'Reach out to Priya.', model: 'qwen3:8b', note: 'Ben is due too',
    looked_up: [{ tool: 'who_to_reach_out_to' }],
  } })
  expect(await screen.findByText('Answers you marked “Not right?” (1)')).toBeTruthy()
  expect(screen.getByText('What was wrong: Ben is due too')).toBeTruthy()

  server.on('DELETE /ask/feedback/1', { removed: 1 })
  server.on('GET /ask/feedback', [])
  await user.click(screen.getByRole('button', { name: 'Remove' }))
  await waitFor(() => expect(screen.queryByText(/Answers you marked/)).toBeNull())
})

test('about one person or a tag: the link, then the picker', async () => {
  const user = userEvent.setup()
  server.on('GET /ask/starters?contact_id=4', {
    starters: ['How did I meet May?', 'When did I last talk to May?'],
    about: { kind: 'person', id: 4, name: 'Maya Chen', first: 'May' },
  })
  server.on('GET /ask/starters?tag=family', { starters: ['Who in family is due?'], about: { kind: 'tag', name: 'family' } })
  server.on('POST /ask/stream', stream(reply('At a conference.', { people: [], follow_ups: [] })))
  open(undefined, '/ask?about=4')
  expect(await screen.findByText('About Maya Chen')).toBeTruthy()
  expect(screen.getByLabelText('Ask about Maya Chen')).toBeTruthy()
  const scope = screen.getByLabelText('About') as HTMLSelectElement
  expect(scope.value).toBe('someone')
  expect(scope.selectedOptions[0].textContent).toBe('Maya Chen')
  await user.click(screen.getByRole('button', { name: 'How did I meet May?' }))
  expect(posts().at(-1)?.body).toMatchObject({ question: 'How did I meet May?', about: { contact_id: 4 } })
  await screen.findByText('At a conference.')

  await waitFor(() => expect(screen.getByRole('option', { name: 'family' })).toBeTruthy())
  await user.selectOptions(scope, 'tag:family')
  expect(where).toBe('/ask?tag=family')
  expect(screen.queryByText('At a conference.')).toBeNull()        // a new focus starts over
  expect(await screen.findByText('About family')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Who in family is due?' })).toBeTruthy()

  await user.selectOptions(scope, 'everyone')
  expect(where).toBe('/ask')
  expect(await screen.findByText('For today')).toBeTruthy()
})

test('?q= (from ⌘K) is asked straight away', async () => {
  server.on('POST /ask/stream', stream(reply('Priya first.')))
  open(undefined, '/ask?q=who%20is%20due%3F')
  expect(await screen.findByText('Priya first.')).toBeTruthy()
  expect(posts().filter((c) => c.path === '/ask/stream')).toHaveLength(1)
  expect(posts()[0].body).toMatchObject({ question: 'who is due?' })
  expect(where).toBe('/ask')
})

test('not set up, or the demo: says so, and the box is off', () => {
  open({ ask: false })
  expect(screen.getByRole('note').textContent).toMatch(/Ask needs Ollama on this Mac with a model that can look things up/)
  expect((screen.getByLabelText('Ask Carmen') as HTMLInputElement).disabled).toBe(true)
  expect(screen.queryByLabelText('Try asking')).toBeNull()
  expect(server.calls).toEqual([])                                   // nothing asked of the server
  cleanup()
  open({ ask: false, demo: true })
  expect(screen.getByRole('note').textContent).toMatch(/The demo has no model/)
})
