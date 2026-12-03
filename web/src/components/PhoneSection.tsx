import { useCallback, useEffect, useState } from 'react'
import { ApiError, get, post } from '../api.ts'
import { useAction } from '../useAction.ts'

interface PhoneInfo { enabled: boolean; host: string | null; url: string | null; login: string | null; sessions: number }

/** Settings → Phone: the app on your phone over Tailscale (your own devices only). */
export default function PhoneSection() {
  const [info, setInfo] = useState<PhoneInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [code, setCode] = useState<{ code: string; until: number } | null>(null)
  const [now, setNow] = useState(() => Date.now())
  const [flash, setFlash] = useState<string | null>(null)
  const act = useAction()

  const load = useCallback(() => {
    get<PhoneInfo>('/phone').then(setInfo).catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load'))
  }, [])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { load() }, [load])
  useEffect(() => {
    if (!code) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [code])

  async function makeCode() {
    const r = await act.run(() => post<{ code: string; minutes: number }>('/session/pair-code'))
    if (r) { setCode({ code: r.code, until: Date.now() + r.minutes * 60_000 }); setNow(Date.now()); setFlash(null) }
  }

  async function logoutOthers() {
    if (!window.confirm('Log out every other browser and phone? (This one stays logged in.)')) return
    const r = await act.run(() => post<{ logged_out: number }>('/session/others/logout'))
    if (r) { setFlash(`Logged out ${r.logged_out} other session(s).`); load() }
  }

  const left = code ? Math.max(0, Math.round((code.until - now) / 1000)) : 0

  return (
    <section className="card stack">
      <h2>Phone</h2>
      {error && <p className="error">{error}</p>}
      {info && !info.enabled && (
        <>
          <p>Use the app on your phone over <strong>Tailscale</strong>: a private network of only your own
            devices, never the open internet. The Mac still does all the sending.</p>
          <ol className="steps small">
            <li>Install Tailscale on this Mac and your phone (tailscale.com/download) and sign in to the same
              account on both.</li>
            <li>In the Tailscale admin console → DNS: turn on <strong>MagicDNS</strong> and
              <strong> HTTPS certificates</strong>.</li>
            <li>In Terminal: <code>crm phone on</code>. Then come back here for a pairing code.</li>
          </ol>
        </>
      )}
      {info?.enabled && (
        <>
          <p>On your phone (with Tailscale on), open <a href={info.url ?? '#'}><strong>{info.url}</strong></a>
            {' '}and enter a pairing code. Only {info.login ?? 'your Tailscale account'} can reach it.</p>
          {code && left > 0 ? (
            <p className="pair-code" aria-live="polite"><span className="code-input">{code.code}</span>
              <span className="muted small"> works once, for {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</span></p>
          ) : (
            <p><button className="primary" disabled={act.busy} onClick={makeCode}>
              {code ? 'That code expired: make another' : 'Make a pairing code'}</button></p>
          )}
          <p className="muted small">Logged in now: {info.sessions} browser(s) and phone(s).</p>
          <p className="small"><button className="link danger-link" disabled={act.busy} onClick={logoutOthers}>
            Log out all the others</button></p>
          <p className="muted small">A phone stays logged in for 30 days. Turn phone access off with
            {' '}<code>crm phone off</code> (that logs every phone out).</p>
        </>
      )}
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok">{flash}</p>}
    </section>
  )
}
