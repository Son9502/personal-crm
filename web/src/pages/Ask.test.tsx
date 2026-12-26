// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { StatusContext } from '../status.ts'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import type { SendStatus } from '../types.ts'
import Ask from './Ask.tsx'

let server: FakeApi
beforeEach(() => { server = fakeApi() })
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

function open(status: Partial<SendStatus> = { ask: true, ask_model: 'qwen3:8b' }) {
  render(<StatusContext.Provider value={{ paused: false, dry_run: false, ...status }}>
    <MemoryRouter initialEntries={['/ask']}><Ask /></MemoryRouter>
  </StatusContext.Provider>)
}

const reply = (answer: string, extra = {}) => ({
  answer, looked_up: [{ tool: 'who_to_reach_out_to', args: {} }], people: [{ id: 3, name: 'Priya Raman' }],
  model: 'qwen3:8b', ...extra,
})

test('asks, shows the answer with links to the people and what it checked, then follows up', async () => {
  const user = userEvent.setup()
  server.on('POST /ask', reply('Reach out to Priya: 30 days.'))
  open()
  const ask = screen.getByRole('button', { name: 'Ask' }) as HTMLButtonElement
  expect(ask.disabled).toBe(true)                                   // nothing typed
  await user.type(screen.getByLabelText('Ask Carmen'), 'who is due?')
  await user.click(ask)
  expect(server.calls.at(-1)?.body).toEqual({ question: 'who is due?', history: [] })
  const turn = (await screen.findByText('Reach out to Priya: 30 days.')).closest('article') as HTMLElement
  expect(within(turn).getByText('who is due?')).toBeTruthy()
  expect(within(turn).getByRole('link', { name: 'Priya Raman' }).getAttribute('href')).toBe('/contacts/3')
  expect(within(turn).getByText(/Checked who’s due · qwen3:8b\. It can be wrong/)).toBeTruthy()
  expect((screen.getByLabelText('Ask a follow-up') as HTMLInputElement).value).toBe('')   // cleared

  server.on('POST /ask', reply('She likes climbing.', { looked_up: [], people: [] }))
  await user.type(screen.getByLabelText('Ask a follow-up'), 'what does she like?{Enter}')
  expect(await screen.findByText('She likes climbing.')).toBeTruthy()
  expect(server.calls.filter((c: Call) => c.method === 'POST').at(-1)?.body).toEqual({
    question: 'what does she like?', history: [{ question: 'who is due?', answer: 'Reach out to Priya: 30 days.' }],
  })
  expect(screen.getByText(/Checked nothing/)).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Start over' }))
  expect(screen.queryByText('She likes climbing.')).toBeNull()
  expect(screen.getByLabelText('Ask Carmen')).toBeTruthy()
})

test('the examples ask straight away; an error says why', async () => {
  const user = userEvent.setup()
  server.on('POST /ask', { status: 400, body: { detail: 'Couldn’t reach Ollama at http://127.0.0.1:11434: is it running?' } })
  open()
  const examples = within(screen.getByLabelText('Try asking')).getAllByRole('button')
  expect(examples.map((b) => b.textContent)).toEqual(['Who should I reach out to?', 'What’s coming up this week?',
    'Who haven’t I talked to in two months?', 'What should I get Maya for her birthday?'])
  await user.click(examples[1])
  expect(server.calls.at(-1)?.body).toEqual({ question: 'What’s coming up this week?', history: [] })
  expect(await screen.findByText(/Couldn’t reach Ollama/)).toBeTruthy()
})

test('not set up, or the demo: says so, and the box is off', () => {
  open({ ask: false })
  expect(screen.getByRole('note').textContent).toMatch(/Ask needs Ollama on this Mac with a model that can look things up/)
  expect((screen.getByLabelText('Ask Carmen') as HTMLInputElement).disabled).toBe(true)
  expect(screen.queryByLabelText('Try asking')).toBeNull()
  cleanup()
  open({ ask: false, demo: true })
  expect(screen.getByRole('note').textContent).toMatch(/The demo has no model/)
})
