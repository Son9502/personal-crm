// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { applyPrefs, DEFAULT_PREFS } from '../prefs.ts'
import { fakeApi, type Call, type FakeApi } from '../testing/fakeApi.ts'
import Tag from './Tag.tsx'

let server: FakeApi
const hol = (id: number, name: string, tags: string[]) => ({ id, name, rule: 'fixed', when: 'Dec 25', next: '2026-12-25',
  greeting: null, lead_days: 3, tags, listed_dates: [] })
const tagRow = { id: 1, name: 'close-friends', every_days: 21, protected: false, reach_out: true, contacts: 2 }

beforeEach(() => {
  localStorage.clear()
  applyPrefs(DEFAULT_PREFS)
  server = fakeApi()
    .on('GET /tags', [tagRow])
    .on('GET /tags/close-friends/contacts', [{ id: 1, name: 'Maya Chen' }, { id: 2, name: 'Priya Raman' }])
    .on('GET /contacts', [])
    .on('GET /holidays', [hol(10, 'Christmas', ['close-friends']), hol(11, 'Easter', []), hol(12, 'New Year', ['Close-Friends'])])
    .on('GET /due?all=false&tag=close-friends', [{ id: 2, name: 'Priya Raman', overdue_by: 15 }])
    .on('GET /messages?tag=close-friends', [])
  vi.stubGlobal('confirm', () => true)
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const open = (q = '') => render(
  <MemoryRouter initialEntries={[`/tags/close-friends${q}`]}>
    <Routes><Route path="/tags/:name" element={<Tag />} /></Routes>
  </MemoryRouter>)

test('opens on Members: counts on the tabs, the summary, and who in it is due now', async () => {
  open()
  expect(await screen.findByText(/2 people · reach out every 21 days · gives 2 holidays/)).toBeTruthy()
  expect(screen.getByRole('tab', { name: /Members/ }).getAttribute('aria-selected')).toBe('true')
  expect(screen.getByRole('tab', { name: /Holidays/ }).textContent).toBe('Holidays2')
  const due = screen.getByRole('region', { name: 'Due now' })
  expect(within(due).getByRole('link', { name: 'Priya Raman' })).toBeTruthy()
  expect(within(due).getByRole('link', { name: 'Open in Reach out' }).getAttribute('href')).toBe('/reach-out?tag=close-friends')
})

test('Holidays: the ones it gives (any case), give another from only the rest, take one back', async () => {
  const user = userEvent.setup()
  server.on('POST /holidays/11/tags', { added: 2, removed: 0, retired: 0 })
    .on('DELETE /holidays/10/tags/close-friends', { added: 0, removed: 2, retired: 0 })
  open('?tab=holidays')
  const card = await screen.findByRole('region', { name: 'Holidays it gives' })
  expect(within(card).getAllByRole('link').map((a) => a.textContent)).toEqual(['Christmas', 'New Year'])
  const give = within(card).getByLabelText('Give a holiday') as HTMLSelectElement
  expect([...give.options].map((o) => o.text)).toEqual(['Choose…', expect.stringMatching(/^Easter/)])   // not the ones it gives
  await user.selectOptions(give, '11')
  await user.click(within(card).getByRole('button', { name: 'Give' }))
  expect(server.calls.find((c: Call) => c.method === 'POST')).toMatchObject({ path: '/holidays/11/tags', body: { tags: ['close-friends'] } })
  expect(await screen.findByText(/close-friends gives Easter now/)).toBeTruthy()
  await user.click(within(card).getByRole('button', { name: 'Stop giving Christmas' }))
  expect(server.calls.some((c: Call) => c.method === 'DELETE' && c.path === '/holidays/10/tags/close-friends')).toBe(true)
})

test('Write one: only the holidays the tag gives', async () => {
  const user = userEvent.setup()
  open('?tab=holidays')
  await user.click(await screen.findByRole('button', { name: 'Write one' }))
  const pick = screen.getByLabelText('Holiday') as HTMLSelectElement
  expect([...pick.options].map((o) => o.text)).toEqual(['Choose…', 'Christmas', 'New Year'])
})

test('Import several: its messages for one of the holidays it gives, one per line', async () => {
  const user = userEvent.setup()
  server.on('POST /messages/import', { holiday: 'Christmas', tag: 'close-friends', added: [{ id: 7 }, { id: 8 }],
    skipped: 1, stale_drafts: [] })
  open('?tab=holidays')
  await user.click(await screen.findByRole('button', { name: 'Import several' }))
  expect(screen.queryByLabelText('For')).toBeNull()                  // the tag is fixed here
  const pick = screen.getByLabelText('Holiday') as HTMLSelectElement
  expect([...pick.options].map((o) => o.text)).toEqual(['Choose…', 'Christmas', 'New Year'])
  await user.type(screen.getByRole('textbox'), 'One, {{first}\nTwo, {{first}')
  const go = screen.getByRole('button', { name: 'Import' }) as HTMLButtonElement
  expect(go.disabled).toBe(true)                                     // no holiday chosen yet
  await user.selectOptions(pick, '10')
  expect(screen.getByText(/They become close-friends’s messages for Christmas/)).toBeTruthy()
  await user.click(go)
  expect(server.calls.find((c: Call) => c.method === 'POST')?.body).toEqual(
    { holiday: 'Christmas', text: 'One, {first}\nTwo, {first}', tag: 'close-friends' })
  expect(await screen.findByText('Added 2 close-friends message(s) for Christmas (1 already there).')).toBeTruthy()
})

test('no holidays yet: nothing to write for, and it says why', async () => {
  server.on('GET /holidays', [hol(11, 'Easter', [])])
  open('?tab=holidays')
  expect(await screen.findByText(/gives no holidays yet, so there's nothing to write for/)).toBeTruthy()
  expect((screen.getByRole('button', { name: 'Write one' }) as HTMLButtonElement).disabled).toBe(true)
  expect((screen.getByRole('button', { name: 'Import several' }) as HTMLButtonElement).disabled).toBe(true)
})

function reportFixtures() {
  const person = (id: number, name: string, total: number, extra = {}) => ({ id, name, kind: 'person', tags: [], sent: total / 2,
    received: total / 2, total, whatsapp: 0, calls: 0, active_months: 1, trend: [], last_contact: null, days_since: 3,
    usual_gap: 5, slipping: false, overdue_by: null, rhythm: '', you_start: null, latest_note: null, ...extra })
  const report = (months: number) => ({ months: [], tag: 'close-friends', last_synced: '2026-12-15 10:00:00', added_since_sync: 0,
    people: [person(1, 'Maya Chen', 400), person(2, 'Priya Raman', 0, { days_since: 40, slipping: true })],
    totals: { contacts: 2, in_touch: 1, quiet: 1, slipping: 1, sent: 200, received: 200, whatsapp: 0, calls: 0 },
    monthly: Array.from({ length: months }, (_, i) => ({ month: `2026-${String(i + 1).padStart(2, '0')}`, sent: 1, received: 2, calls: 0 })),
    averages: { you_start: null, sent_per_month: null, received_per_month: null, calls_per_month: null } })
  const tags = { months: [], last_synced: null, tags: [{ name: 'close-friends', members: 2, in_touch: 1, reached_30d: 1, quiet: [],
    median_gap: 9, slipping: ['Priya Raman'], sent: 200, received: 200 }] }
  return { person, report, tags }
}

test('Report: its own numbers, month by month and member by member', async () => {
  const user = userEvent.setup()
  const { report, tags } = reportFixtures()
  server.on('GET /report?tag=close-friends&months=6&sort=most', report(6)).on('GET /report/tags?months=6', tags)
    .on('GET /report?tag=close-friends&months=12&sort=most', report(12)).on('GET /report/tags?months=12', tags)
  open('?tab=report')
  expect(await screen.findAllByText('400')).toHaveLength(2)                               // the tile, and Maya's row
  expect(screen.getByText(/of 2 in 6 months · 1 in the last 30 days/)).toBeTruthy()
  expect(screen.getByText('9 days')).toBeTruthy()                                        // the middle member's gap
  expect(screen.getByText('slipping')).toBeTruthy()
  expect(screen.getByText(/Not in touch in the last 6 months: Priya Raman\./)).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Open in the Report' }).getAttribute('href')).toBe('/report?tag=close-friends')
  await user.click(screen.getByRole('button', { name: '12 months' }))
  expect(await screen.findByText(/in 12 months/)).toBeTruthy()
})

test('Report: the members table pages, with per page like every list', async () => {
  const user = userEvent.setup()
  const { person, report, tags } = reportFixtures()
  const many = { ...report(6), people: Array.from({ length: 30 }, (_, i) => person(i + 1, `Member ${i + 1}`, 100 - i)) }
  server.on('GET /report?tag=close-friends&months=6&sort=most', many).on('GET /report/tags?months=6', tags)
  open('?tab=report')
  expect(await screen.findByText('1–25 of 30 members')).toBeTruthy()
  expect(screen.getAllByRole('row')).toHaveLength(26)                      // the header and 25
  await user.selectOptions(screen.getByLabelText(/Show/), '10')
  expect(screen.getAllByRole('row')).toHaveLength(11)
  await user.click(screen.getByRole('button', { name: 'Next page' }))
  expect(screen.getByText('11–20 of 30 members')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Member 11' })).toBeTruthy()
  expect(localStorage.getItem('pageSize:tag-report')).toBe('10')            // remembered for every tag's report
})

test('What you call them: everyone without one, or Add to theirs / Replace theirs for the rest', async () => {
  const user = userEvent.setup()
  server.on('POST /tags/close-friends/terms', { set: 1, kept: 1, too_many: [], terms: 'bestie' })
  open()
  const card = await screen.findByRole('region', { name: 'What you call them' })
  const set = within(card).getByRole('button', { name: 'Set' }) as HTMLButtonElement
  expect(set.disabled).toBe(true)                                    // nothing typed yet
  const how = within(card).getByLabelText('If they have their own') as HTMLSelectElement
  expect([...how.options].map((o) => o.text)).toEqual(['Keep theirs', 'Add to theirs', 'Replace theirs'])
  await user.type(within(card).getByLabelText('Call everyone in close-friends'), 'bestie')
  await user.click(set)
  expect(server.calls.find((c: Call) => c.method === 'POST')?.body).toEqual({ terms: 'bestie', add: false, replace: false })
  expect(await screen.findByText(/1 now called bestie; 1 kept their own/)).toBeTruthy()

  server.on('POST /tags/close-friends/terms', { set: 1, kept: 0, too_many: ['Maya Chen'], terms: 'bestie' })
  await user.type(within(card).getByLabelText('Call everyone in close-friends'), 'bestie')
  await user.selectOptions(how, 'add')
  await user.click(set)
  expect(server.calls.filter((c: Call) => c.method === 'POST').at(-1)?.body).toEqual({ terms: 'bestie', add: true, replace: false })
  expect(await screen.findByText('1 now also called bestie; over 5 words with these, so left as they are: Maya Chen.')).toBeTruthy()

  server.on('POST /tags/close-friends/terms', { set: 2, kept: 0, too_many: [], terms: 'bestie' })
  await user.type(within(card).getByLabelText('Call everyone in close-friends'), 'bestie')
  await user.selectOptions(how, 'replace')
  await user.click(set)
  expect(server.calls.filter((c: Call) => c.method === 'POST').at(-1)?.body).toEqual({ terms: 'bestie', add: false, replace: true })
  expect(await screen.findByText('2 now called bestie.')).toBeTruthy()
})

test('What you call them, for only the people ticked in Members: replace theirs, or add to them', async () => {
  const user = userEvent.setup()
  server.on('POST /tags/close-friends/terms', { set: 1, kept: 0, too_many: [], terms: 'sis' })
  open()
  const card = await screen.findByRole('region', { name: 'What you call them' })
  expect(within(card).getByLabelText('Call everyone in close-friends')).toBeTruthy()
  await user.click(screen.getByRole('checkbox', { name: 'Tick Priya Raman' }))
  const box = within(card).getByLabelText('Call the 1 ticked person')
  const how = within(card).getByLabelText('If they have their own') as HTMLSelectElement
  expect([...how.options].map((o) => o.text)).toEqual(['Add to theirs', 'Replace theirs'])   // ticked: always change
  expect(how.value).toBe('replace')
  expect(screen.getByRole('button', { name: 'Remove 1 from close-friends' })).toBeTruthy()  // the same ticks
  await user.type(box, 'sis')
  await user.click(within(card).getByRole('button', { name: 'Set' }))
  expect(server.calls.find((c: Call) => c.method === 'POST')?.body).toEqual(
    { terms: 'sis', add: false, replace: true, contact_ids: [2] })
  expect(await screen.findByText('1 now called sis.')).toBeTruthy()
  expect((screen.getByRole('checkbox', { name: 'Tick Priya Raman' }) as HTMLInputElement).checked).toBe(false)
  await user.click(screen.getByRole('checkbox', { name: 'Tick Priya Raman' }))
  await user.selectOptions(within(card).getByLabelText('If they have their own'), 'add')
  await user.type(within(card).getByLabelText('Call the 1 ticked person'), 'queen')
  await user.click(within(card).getByRole('button', { name: 'Set' }))
  expect(server.calls.filter((c: Call) => c.method === 'POST').at(-1)?.body).toEqual(
    { terms: 'queen', add: true, replace: false, contact_ids: [2] })
})

test('Time zone: everyone in it (keeping their own), or only the people ticked', async () => {
  const user = userEvent.setup()
  server.on('GET /time-zones/common', [{ zone: 'Europe/London', label: 'London' }])
    .on('POST /tags/close-friends/time-zone', { set: 1, kept: 1, zone: 'Europe/London' })
  open()
  const card = await screen.findByRole('region', { name: 'Time zone' })
  const box = within(card).getByLabelText('For everyone in close-friends') as HTMLSelectElement
  await within(card).findByRole('option', { name: /^London — Europe\/London/ })
  await user.selectOptions(box, 'Europe/London')
  await user.click(within(card).getByRole('button', { name: 'Set' }))
  expect(server.calls.filter((c: Call) => c.method === 'POST').at(-1)?.body).toEqual({ zone: 'Europe/London', replace: false })
  expect(await screen.findByText(/1 now on Europe\/London; 1 kept their own/)).toBeTruthy()
  server.on('POST /tags/close-friends/time-zone', { set: 1, kept: 0, zone: 'Europe/London' })
  await user.click(screen.getByRole('checkbox', { name: 'Tick Maya Chen' }))
  expect(within(card).queryByLabelText('Also change people who have their own')).toBeNull()
  await user.selectOptions(within(card).getByLabelText('For the 1 ticked person'), 'Europe/London')
  await user.click(within(card).getByRole('button', { name: 'Set' }))
  expect(server.calls.filter((c: Call) => c.method === 'POST').at(-1)?.body).toEqual({ zone: 'Europe/London', contact_ids: [1] })
})
