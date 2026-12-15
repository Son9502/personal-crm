import { afterEach, describe, expect, test, vi } from 'vitest'
import { ApiError, del, get, patch, post, setUnauthorizedHandler } from './api.ts'
import { fakeApi } from './testing/fakeApi.ts'

afterEach(() => { vi.unstubAllGlobals(); setUnauthorizedHandler(() => {}) })

describe('api', () => {
  test('GET returns the JSON; POST, PATCH and DELETE send theirs', async () => {
    const server = fakeApi()
      .on('GET /contacts', [{ id: 1 }])
      .on('POST /outbox/4/approve', { ok: true })
      .on('PATCH /outbox/4', { ok: true })
      .on('DELETE /tags/x', { status: 204 })
    expect(await get('/contacts')).toEqual([{ id: 1 }])
    await post('/outbox/4/approve')
    await patch('/outbox/4', { body: 'Hi' })
    expect(await del('/tags/x')).toBeNull()
    expect(server.calls.map((c) => [c.method, c.path, c.body])).toEqual([
      ['GET', '/contacts', undefined],
      ['POST', '/outbox/4/approve', {}],          // POST always sends a body
      ['PATCH', '/outbox/4', { body: 'Hi' }],
      ['DELETE', '/tags/x', undefined],
    ])
  })

  test("the server's message becomes the error", async () => {
    fakeApi().on('POST /outbox/4/approve', { status: 400, body: { detail: 'Already sent' } })
    const err = await post('/outbox/4/approve').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 400, message: 'Already sent' })
  })

  test('a form error names the field', async () => {
    fakeApi().on('PATCH /outbox/4', { status: 422, body: { detail: [{ loc: ['body', 'send_at'], msg: 'bad time' }] } })
    await expect(patch('/outbox/4', {})).rejects.toThrow('send_at: bad time')
  })

  test('no message (or no JSON) still says what happened', async () => {
    fakeApi().on('GET /status', { status: 502 })
    await expect(get('/status')).rejects.toThrow('Request failed (502)')
  })

  test('a 401 logs you out, except when checking the session itself', async () => {
    const loggedOut = vi.fn()
    setUnauthorizedHandler(loggedOut)
    fakeApi().on('GET /drafts', { status: 401 }).on('GET /session', { status: 401 })
    await expect(get('/session')).rejects.toBeInstanceOf(ApiError)
    expect(loggedOut).not.toHaveBeenCalled()
    await expect(get('/drafts')).rejects.toBeInstanceOf(ApiError)
    expect(loggedOut).toHaveBeenCalledOnce()
  })
})
