// For tests: a stand-in for the server. Answers fetch() from a table of routes and keeps
// every request, so a test can check what the app sent. Nothing leaves the test.
import { vi } from 'vitest'

export interface Call { method: string; path: string; body: unknown }
type Reply = unknown | { status: number; body?: unknown } | { ndjson: unknown[] } | Response | ((call: Call) => unknown)

export interface FakeApi {
  calls: Call[]
  /** Answer "METHOD /path" (exact; the query string included) with JSON, a status, a stream
   *  ({ ndjson: [...] }: one JSON object a line), or a function. */
  on(route: string, reply: Reply): FakeApi
}

const isStatus = (r: unknown): r is { status: number; body?: unknown } =>
  typeof r === 'object' && r !== null && 'status' in r && typeof (r as { status: unknown }).status === 'number'

/** Replace fetch for this test. Unknown routes answer 404, so a missing stub shows up. */
export function fakeApi(): FakeApi {
  const routes = new Map<string, Reply>()
  const calls: Call[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = (init.method ?? 'GET').toUpperCase()
    const body = typeof init.body === 'string' ? JSON.parse(init.body) : init.body ?? undefined
    const call = { method, path: url, body }
    calls.push(call)
    let reply = routes.get(`${method} ${url}`)
    if (reply === undefined) reply = { status: 404, body: { detail: `No fake for ${method} ${url}` } }
    if (typeof reply === 'function') reply = reply(call)
    if (reply instanceof Response) return reply       // e.g. a stream a test feeds a line at a time
    if (typeof reply === 'object' && reply !== null && 'ndjson' in reply) {
      const text = (reply as { ndjson: unknown[] }).ndjson.map((e) => JSON.stringify(e)).join('\n') + '\n'
      return new Response(text, { status: 200, headers: { 'Content-Type': 'application/x-ndjson' } })
    }
    const { status, body: out } = isStatus(reply) ? reply : { status: 200, body: reply }
    return new Response(status === 204 ? null : JSON.stringify(out ?? null),
      { status, headers: { 'Content-Type': 'application/json' } })
  }))
  const api: FakeApi = { calls, on(route, reply) { routes.set(route, reply); return api } }
  return api
}
