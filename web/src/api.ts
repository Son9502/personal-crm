// Every call goes to the same server that serves the app, with the session cookie.
// A 401 means the session ended (e.g. `crm serve` restarted): the app shows the login.

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

let onUnauthorized: () => void = () => {}
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler
}

/** What the server says when it has no such route at all (its own errors are worded,
 *  like "No contact #5"): the page is newer than the running server. */
export const OLD_SERVER = 'The server is running older code than this page: restart it (make restart), then try again.'

function detail(body: unknown, status: number): string {
  const d = (body as { detail?: unknown } | null)?.detail
  if ((status === 404 && d === 'Not Found') || (status === 405 && d === 'Method Not Allowed')) return OLD_SERVER
  if (typeof d === 'string') return d
  if (Array.isArray(d)) {
    return d.map((e) => `${(e.loc ?? []).slice(1).join('.')}: ${e.msg}`).join('; ')
  }
  return `Request failed (${status})`
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: 'same-origin',
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (!res.ok) {
    if (res.status === 401 && path !== '/session') onUnauthorized()
    throw new ApiError(res.status, detail(data, res.status))
  }
  return data as T
}

/** Upload a file as the request body (e.g. an attachment), not JSON. */
export async function putFile<T>(path: string, file: File): Promise<T> {
  const url = `${path}${path.includes('?') ? '&' : '?'}name=${encodeURIComponent(file.name)}`
  const res = await fetch(url, {
    method: 'PUT', credentials: 'same-origin',
    headers: { 'Content-Type': file.type || 'application/octet-stream' }, body: file,
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    if (res.status === 401) onUnauthorized()
    throw new ApiError(res.status, detail(data, res.status))
  }
  return data as T
}

/** POST, then read the answer as it comes: one JSON object a line (application/x-ndjson),
 *  each handed to onEvent. A refusal before it starts throws like any other call. */
export async function postStream(path: string, body: unknown, onEvent: (event: unknown) => void): Promise<void> {
  const res = await fetch(path, {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    if (res.status === 401) onUnauthorized()
    throw new ApiError(res.status, detail(data, res.status))
  }
  const reader = res.body?.getReader()
  if (!reader) throw new ApiError(500, 'The server sent nothing back')
  const decoder = new TextDecoder()
  let rest = ''
  for (;;) {
    const { value, done } = await reader.read()
    rest += decoder.decode(value, { stream: !done })
    const lines = rest.split('\n')
    rest = lines.pop() ?? ''
    for (const line of lines) if (line.trim()) onEvent(JSON.parse(line))
    if (done) break
  }
  if (rest.trim()) onEvent(JSON.parse(rest))
}

export const get = <T,>(path: string) => api<T>('GET', path)
export const post = <T,>(path: string, body?: unknown) => api<T>('POST', path, body ?? {})
export const patch = <T,>(path: string, body: unknown) => api<T>('PATCH', path, body)
export const put = <T,>(path: string, body: unknown) => api<T>('PUT', path, body)
export const del = <T,>(path: string) => api<T>('DELETE', path)
