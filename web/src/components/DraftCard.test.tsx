// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { applyPrefs, DEFAULT_PREFS } from '../prefs.ts'
import { fakeApi, type FakeApi } from '../testing/fakeApi.ts'
import type { OutboxItem } from '../types.ts'
import DraftCard from './DraftCard.tsx'

let server: FakeApi
beforeEach(() => {
  applyPrefs(DEFAULT_PREFS)
  server = fakeApi().on('GET /contacts/photo-ids', {})
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const inDays = (n: number) => {
  const d = new Date()
  d.setDate(d.getDate() + n)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function draft(fields: Partial<OutboxItem> = {}): OutboxItem {
  return {
    id: 12, send_on: inDays(3), status: 'draft', body: 'Happy birthday, Maya!', error: null,
    attempted_at: null, sent_at: null, source: 'default', note: null, contact_id: 1, occasion_id: 5,
    name: 'Maya Chen', kind: 'person', label: 'Birthday', holiday_id: null, tag_choices: [],
    send_via: 'messages', sent_via: null, ...fields,
  } as OutboxItem
}

function show(item: OutboxItem) {
  const onChanged = vi.fn()
  render(<DraftCard item={item} onChanged={onChanged} />)
  return { onChanged, user: userEvent.setup() }
}

describe('DraftCard', () => {
  test('shows who, what for, when and the text', () => {
    show(draft())
    expect(screen.getByText('Maya Chen')).toBeTruthy()
    expect(screen.getByText(/Birthday/)).toBeTruthy()
    expect(screen.getByText(/#12 ·.*in 3 days/)).toBeTruthy()
    expect(screen.getByText('Happy birthday, Maya!')).toBeTruthy()
  })

  test('Approve asks the server, then tells the page', async () => {
    server.on('POST /outbox/12/approve', { ok: true })
    const { onChanged, user } = show(draft())
    await user.click(screen.getByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(onChanged).toHaveBeenCalledOnce())
    expect(server.calls.at(-1)).toMatchObject({ method: 'POST', path: '/outbox/12/approve' })
  })

  test("a refusal shows the server's reason and changes nothing", async () => {
    server.on('POST /outbox/12/approve', { status: 400, body: { detail: 'Sending is paused' } })
    const { onChanged, user } = show(draft())
    await user.click(screen.getByRole('button', { name: 'Approve' }))
    expect(await screen.findByText('Sending is paused')).toBeTruthy()
    expect(onChanged).not.toHaveBeenCalled()
    expect((screen.getByRole('button', { name: 'Approve' }) as HTMLButtonElement).disabled).toBe(false)
  })

  test('Edit: Save sends the new text; Save waits for a change; Cancel puts it back', async () => {
    server.on('PATCH /outbox/12', { ok: true })
    const { onChanged, user } = show(draft())
    await user.click(screen.getByRole('button', { name: 'Edit' }))
    const box = screen.getByRole('textbox')
    const save = screen.getByRole('button', { name: 'Save' }) as HTMLButtonElement
    expect(save.disabled).toBe(true)                       // nothing changed yet
    await user.clear(box)
    await user.type(box, 'Happy birthday!! 🎉')
    await user.click(save)
    await waitFor(() => expect(onChanged).toHaveBeenCalledOnce())
    expect(server.calls.at(-1)).toMatchObject({ method: 'PATCH', path: '/outbox/12', body: { body: 'Happy birthday!! 🎉' } })
  })

  test('Cancel leaves the text as it was', async () => {
    const { user } = show(draft())
    await user.click(screen.getByRole('button', { name: 'Edit' }))
    await user.type(screen.getByRole('textbox'), ' typo')
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.getByText('Happy birthday, Maya!')).toBeTruthy()
    expect(server.calls.filter((c) => c.method !== 'GET')).toEqual([])
  })

  test('Skip and Redraft', async () => {
    server.on('POST /outbox/12/skip', { ok: true }).on('POST /outbox/12/redraft', { ok: true })
    const { onChanged, user } = show(draft())
    await user.click(screen.getByRole('button', { name: 'Redraft' }))
    await user.click(screen.getByRole('button', { name: 'Skip' }))
    await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(2))
    expect(server.calls.filter((c) => c.method === 'POST').map((c) => c.path))
      .toEqual(['/outbox/12/redraft', '/outbox/12/skip'])
  })

  test('a written message (no occasion) has no Redraft; a pool or tag one can Reroll, a personal one can’t', () => {
    show(draft({ occasion_id: null, label: 'Message', source: null }))
    expect(screen.queryByRole('button', { name: 'Redraft' })).toBeNull()
    cleanup()
    show(draft({ source: 'pool' }))
    expect(screen.getByRole('button', { name: 'Reroll' }).getAttribute('title')).toMatch(/from the pool/)
    cleanup()
    show(draft({ source: 'tag' }))
    expect(screen.getByRole('button', { name: 'Reroll' }).getAttribute('title')).toMatch(/the tag’s messages/)
    cleanup()
    show(draft({ source: 'personal' }))
    expect(screen.queryByRole('button', { name: 'Reroll' })).toBeNull()
  })

  test('approved: no Approve; skipped: only Unskip', () => {
    show(draft({ status: 'approved' }))
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Skip' })).toBeTruthy()
    cleanup()
    show(draft({ status: 'skipped' }))
    expect(screen.getByRole('button', { name: 'Unskip' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Skip' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
  })

  test('approved for WhatsApp and due: the one-tap link, and Mark sent', () => {
    show(draft({
      status: 'approved', send_on: inDays(0), send_via: 'whatsapp',
      whatsapp: { app_link: 'whatsapp://send?phone=15550100&text=Hi', web_link: null, due: true },
    }))
    expect(screen.getByRole('link', { name: 'Send on WhatsApp' }).getAttribute('href')).toMatch(/^whatsapp:\/\/send/)
    expect(screen.getByRole('button', { name: 'Mark sent' })).toBeTruthy()
  })

  test('for WhatsApp: when Carmen will text you to send it, then that it did', () => {
    const later = draft({
      status: 'draft', send_via: 'whatsapp',
      whatsapp: { app_link: null, web_link: null, due: false, nudge_at: '2026-12-31T17:00-06:00', nudged_at: null },
    })
    const { rerender } = render(<DraftCard item={later} onChanged={() => {}} />)
    expect(screen.getByText(/^Carmen texts you to send it at .+, once it’s approved\.$/)).toBeTruthy()
    rerender(<DraftCard item={{ ...later, status: 'approved',
      whatsapp: { ...later.whatsapp!, nudged_at: '2026-12-31 23:00:00' } }} onChanged={() => {}} />)
    expect(screen.getByText(/^Carmen texted you to send it \(.+\)\.$/)).toBeTruthy()
    expect(screen.queryByText(/Carmen texts you/)).toBeNull()
  })
})
