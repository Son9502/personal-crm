// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test } from 'vitest'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import ZoneFill from './ZoneFill.tsx'
import ZonePicker from './ZonePicker.tsx'

let server: FakeApi
const brazil = { code: '55', country: 'Brazil',
  zones: [{ zone: 'America/Sao_Paulo', label: 'São Paulo' }, { zone: 'America/Manaus', label: 'Manaus' }],
  people: [{ id: 3, name: 'Cy Silva', handle: '+5511912345678' }, { id: 9, name: 'Rui Lima', handle: '+5521998765432' }] }

beforeEach(() => {
  localStorage.clear()
  server = fakeApi()
    .on('GET /time-zones/fill', { fill: [], choose: brazil.people.map((p) => ({ ...p, country: 'Brazil', code: '55' })), countries: [brazil] })
    .on('GET /time-zones/common', [{ zone: 'Europe/London', label: 'London' }, { zone: 'Asia/Tokyo', label: 'Tokyo' }])
})
afterEach(cleanup)

test('a country with several zones: pick one for its people at once, unticking anyone it doesn’t fit', async () => {
  const user = userEvent.setup()
  server.on('POST /contacts/time-zone', { set: 1, kept: 0, zone: 'America/Manaus' })
  render(<MemoryRouter><ZoneFill /></MemoryRouter>)
  const group = await screen.findByRole('group', { name: 'People in Brazil' })
  expect(within(group).getByText('2 people in Brazil')).toBeTruthy()
  const zone = within(group).getByLabelText('Time zone in Brazil') as HTMLSelectElement
  expect([...zone.options].map((o) => o.text.split(' — ')[0])).toEqual(['Choose…', 'São Paulo', 'Manaus', 'Other…'])   // its own zones
  expect(zone.options[1].text).toMatch(/^São Paulo — America\/Sao_Paulo UTC-3 \(.+ there\)$/)   // offset and time there
  const set = within(group).getByRole('button', { name: 'Set for 2' }) as HTMLButtonElement
  expect(set.disabled).toBe(true)                                    // no zone yet
  await user.selectOptions(zone, 'America/Manaus')
  await user.click(within(group).getByRole('checkbox', { name: 'Tick Rui Lima' }))
  await user.click(within(group).getByRole('button', { name: 'Set for 1' }))
  expect(server.calls.find((c: Call) => c.method === 'POST')).toMatchObject(
    { path: '/contacts/time-zone', body: { ids: [3], zone: 'America/Manaus' } })
  expect(await screen.findByText('Set 1 in Brazil to Manaus.')).toBeTruthy()
})

test('the zone box: the common ones, None when allowed, and Other… for any name', async () => {
  const user = userEvent.setup()
  let value = ''
  const { rerender } = render(<ZonePicker id="z" label="Time zone" value={value} allowNone
    onChange={(z) => { value = z }} />)
  const box = screen.getByLabelText('Time zone') as HTMLSelectElement
  await screen.findByRole('option', { name: /^London — Europe\/London UTC/ })
  expect([...box.options].map((o) => o.text.split(' — ')[0])).toEqual(['None: my daily run time', 'London', 'Tokyo', 'Other…'])
  expect(box.options[2].text).toMatch(/^Tokyo — Asia\/Tokyo UTC\+9 \(.+ there\)$/)
  await user.selectOptions(box, 'Asia/Tokyo')
  expect(value).toBe('Asia/Tokyo')
  await user.selectOptions(box, '__other')
  rerender(<ZonePicker id="z" label="Time zone" value="Europe/Lisbon" allowNone onChange={(z) => { value = z }} />)
  expect((screen.getByLabelText('Time zone: name') as HTMLInputElement).value).toBe('Europe/Lisbon')   // not listed: typed
})

test('type a city: its matches with their zones, and the one picked is chosen in the box', async () => {
  const user = userEvent.setup()
  server.on('GET /time-zones/cities?q=Portland', [
    { city: 'Portland', region: 'Oregon', country: 'US', zone: 'America/Los_Angeles', label: 'Portland, Oregon, US' },
    { city: 'Portland', region: 'Maine', country: 'US', zone: 'America/New_York', label: 'Portland, Maine, US' }])
    .on('GET /time-zones/cities?q=Zzyzx', [])
  let value = ''
  const { rerender } = render(<ZonePicker id="z" label="Time zone" value={value} allowNone onChange={(z) => { value = z }} />)
  const city = screen.getByLabelText('Time zone: city')
  await user.type(city, 'Portland')
  const found = await screen.findByRole('list', { name: 'Matching cities' })
  const choices = within(found).getAllByRole('button')
  expect(choices.map((b) => b.textContent?.split(' America/')[0])).toEqual(['Portland, Oregon, US', 'Portland, Maine, US'])
  expect(choices[1].textContent).toMatch(/America\/New_York UTC-[45] \(.+ there\)$/)
  await user.click(choices[1])
  expect(value).toBe('America/New_York')
  rerender(<ZonePicker id="z" label="Time zone" value={value} allowNone onChange={(z) => { value = z }} />)
  const box = screen.getByLabelText('Time zone') as HTMLSelectElement
  expect(box.value).toBe('America/New_York')                                  // added to the box, chosen
  expect(box.selectedOptions[0].text).toMatch(/^Portland, Maine, US — America\/New_York/)
  expect((city as HTMLInputElement).value).toBe('')
  expect(screen.queryByRole('list', { name: 'Matching cities' })).toBeNull()
  await user.type(city, 'Zzyzx')
  expect(await screen.findByRole('status')).toHaveProperty('textContent', expect.stringMatching(/^No city by that name/))
})
