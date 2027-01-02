// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { applyPrefs, DEFAULT_PREFS } from '../prefs.ts'
import { fakeApi, type FakeApi } from '../testing/fakeApi.ts'
import ContactPage from './Contact.tsx'

// GET /contacts/1 for a made-up Sam, as the API gives it: his mobile is named, his email isn't.
const sam = {"id": 1, "name": "Sam Lee", "nickname": null, "kind": "person", "handle": "+12065550101", "notes": null, "service": null, "timezone": null, "wants_personal": 0, "llm_private": 0, "terms": null, "first_name": null, "last_name": null, "send_via": "messages", "archived_at": null, "photo_id": null, "photo_source": null, "is_me": false, "detected_service": null, "occasions": [], "last_contact": "", "tags": [], "whatsapp_ok": true, "service_counts": null, "whatsapp_suggestion": null, "first": "Sam", "last": "Lee", "how_met": null, "keep_in_touch": {"own_every_days": null, "every_days": null, "every_from": null, "every_text": "not set", "snoozed_until": null, "due": false, "summary": null, "due_in": null, "holiday_only": null}, "latest_note": null, "other_handles": ["sam@example.com"], "handles": [{"handle": "+12065550101", "label": "Mobile", "main": true, "kind": "phone"}, {"handle": "sam@example.com", "label": null, "main": false, "kind": "email"}], "last_sent_at": null, "last_received_at": null, "whatsapp_last_sent_at": null, "whatsapp_last_received_at": null, "calls": {"last_call_at": null, "last_outgoing_at": null, "last_incoming_at": null, "months": 3, "outgoing": 0, "incoming": 0, "missed": 0, "minutes": 0}, "timezone_choices": {"suggested": null, "common": [{"zone": "Pacific/Honolulu", "label": "Honolulu (Hawaii)"}, {"zone": "America/Anchorage", "label": "Anchorage (Alaska)"}, {"zone": "America/Los_Angeles", "label": "Los Angeles (US Pacific)"}, {"zone": "America/Denver", "label": "Denver (US Mountain)"}, {"zone": "America/Phoenix", "label": "Phoenix (Arizona)"}, {"zone": "America/Chicago", "label": "Chicago (US Central)"}, {"zone": "America/Mexico_City", "label": "Mexico City"}, {"zone": "America/New_York", "label": "New York (US Eastern)"}, {"zone": "America/Toronto", "label": "Toronto"}, {"zone": "America/Bogota", "label": "Bogotá"}, {"zone": "America/Sao_Paulo", "label": "São Paulo"}, {"zone": "America/Argentina/Buenos_Aires", "label": "Buenos Aires"}, {"zone": "Europe/London", "label": "London"}, {"zone": "Europe/Dublin", "label": "Dublin"}, {"zone": "Europe/Lisbon", "label": "Lisbon"}, {"zone": "Africa/Lagos", "label": "Lagos"}, {"zone": "Europe/Paris", "label": "Paris"}, {"zone": "Europe/Berlin", "label": "Berlin"}, {"zone": "Europe/Madrid", "label": "Madrid"}, {"zone": "Europe/Rome", "label": "Rome"}, {"zone": "Africa/Johannesburg", "label": "Johannesburg"}, {"zone": "Africa/Cairo", "label": "Cairo"}, {"zone": "Europe/Athens", "label": "Athens"}, {"zone": "Africa/Nairobi", "label": "Nairobi"}, {"zone": "Europe/Istanbul", "label": "Istanbul"}, {"zone": "Europe/Moscow", "label": "Moscow"}, {"zone": "Asia/Dubai", "label": "Dubai"}, {"zone": "Asia/Karachi", "label": "Karachi"}, {"zone": "Asia/Kolkata", "label": "India"}, {"zone": "Asia/Bangkok", "label": "Bangkok"}, {"zone": "Asia/Singapore", "label": "Singapore"}, {"zone": "Asia/Shanghai", "label": "Beijing / Shanghai"}, {"zone": "Asia/Hong_Kong", "label": "Hong Kong"}, {"zone": "Asia/Manila", "label": "Manila"}, {"zone": "Asia/Seoul", "label": "Seoul"}, {"zone": "Asia/Tokyo", "label": "Tokyo"}, {"zone": "Australia/Sydney", "label": "Sydney / Melbourne"}, {"zone": "Pacific/Auckland", "label": "Auckland"}]}, "outbox": []}

let server: FakeApi
beforeEach(() => {
  localStorage.clear()
  applyPrefs(DEFAULT_PREFS)
  server = fakeApi()
    .on('GET /contacts/1', sam)
    .on('GET /outbox', [])
    .on('GET /contacts/1/activity?months=12', { months: [], last_synced: null, rhythm: { text: 'no rhythm yet', slipping: false } })
    .on('GET /tags', [])
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const open = () => render(<MemoryRouter initialEntries={['/contacts/1']}>
  <Routes><Route path="/contacts/:id" element={<ContactPage />} /></Routes></MemoryRouter>)

test('says what the number messages go to is', async () => {
  open()
  expect(await screen.findAllByText(/Mobile: \+12065550101/)).toHaveLength(2)   // Sends to, and the menu
  const options = [...(screen.getByLabelText('Messages go to') as HTMLSelectElement).options].map((o) => o.text)
  expect(options).toEqual(['Mobile: +12065550101', 'sam@example.com'])
})

test('Edit: name each number, including one added in the same edit; only changed names are sent', async () => {
  const user = userEvent.setup()
  server.on('PATCH /contacts/1', sam)
  open()
  await user.click(await screen.findByRole('button', { name: 'Edit' }))
  expect((screen.getByLabelText(/^\+12065550101/) as HTMLInputElement).value).toBe('Mobile')
  await user.type(screen.getByLabelText('sam@example.com'), 'Work')
  const others = screen.getByLabelText(/Other numbers \/ emails/)
  await user.type(others, ', +12065550199')
  await user.type(await screen.findByLabelText('+12065550199'), 'Home')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  const sent = server.calls.find((c) => c.method === 'PATCH')
  expect(sent?.body).toEqual({ other_handles: ['sam@example.com', '+12065550199'],
    handle_labels: { 'sam@example.com': 'Work', '+12065550199': 'Home' } })
})

test('Edit: emptying a name takes it off', async () => {
  const user = userEvent.setup()
  server.on('PATCH /contacts/1', sam)
  open()
  await user.click(await screen.findByRole('button', { name: 'Edit' }))
  await user.clear(screen.getByLabelText(/^\+12065550101/))
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(server.calls.find((c) => c.method === 'PATCH')?.body).toEqual({ handle_labels: { '+12065550101': '' } })
})
