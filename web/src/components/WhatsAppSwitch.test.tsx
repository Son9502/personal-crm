// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import WhatsAppSwitch from './WhatsAppSwitch.tsx'

let server: FakeApi
let left: { id: number; name: string; whatsapp: number; messages: number }[]
beforeEach(() => {
  left = [
    { id: 1, name: 'Ade Bello', whatsapp: 40, messages: 2 },
    { id: 2, name: 'Bea Kim', whatsapp: 6, messages: 5 },
  ]
  server = fakeApi()
    .on('GET /whatsapp/suggestions', () => left)
    .on('POST /whatsapp/suggestions/switch', (c: Call) => {
      const ids = (c.body as { ids: number[] }).ids
      left = left.filter((r) => !ids.includes(r.id))
      return { switched: ids.length }
    })
    .on('POST /whatsapp/suggestions/keep', (c: Call) => {
      const ids = (c.body as { ids: number[] }).ids
      left = left.filter((r) => !ids.includes(r.id))
      return { kept: ids.length }
    })
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const show = () => render(<MemoryRouter><WhatsAppSwitch /></MemoryRouter>)

test('says how many, and lists them with their counts when you review', async () => {
  const user = userEvent.setup()
  show()
  expect(await screen.findByText('2 people')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Review' }))
  expect(screen.getByRole('link', { name: 'Ade Bello' }).getAttribute('href')).toBe('/contacts/1')
  expect(screen.getByText(/WhatsApp 40 · Messages 2/)).toBeTruthy()
})

test('switches who you tick; keeps the rest on Messages if you say so', async () => {
  const user = userEvent.setup()
  show()
  await user.click(await screen.findByRole('button', { name: 'Review' }))
  await user.click(screen.getByRole('checkbox', { name: /Bea Kim/ }))          // untick Bea
  await user.click(screen.getByRole('button', { name: 'Send 1 on WhatsApp' }))
  expect(await screen.findByText(/1 now on WhatsApp/)).toBeTruthy()
  expect(server.calls.find((c) => c.path.endsWith('/switch'))?.body).toEqual({ ids: [1] })
  await user.click(screen.getByRole('button', { name: 'Review' }))
  await user.click(screen.getByRole('checkbox', { name: /Bea Kim/ }))
  await user.click(screen.getByRole('button', { name: 'Keep the other 1 on Messages' }))
  expect(await screen.findByText(/Kept 1 on Messages/)).toBeTruthy()
  expect(server.calls.find((c) => c.path.endsWith('/keep'))?.body).toEqual({ ids: [2] })
})

test('nobody to suggest: nothing shown', async () => {
  left = []
  const { container } = show()
  await vi.waitFor(() => expect(server.calls.length).toBe(1))
  expect(container.textContent).toBe('')
})
