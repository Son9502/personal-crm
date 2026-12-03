import { useState, type FormEvent } from 'react'
import { ApiError, post } from '../api.ts'

/** Log in with the API token (on the Mac) or a one-time pairing code (on a phone, through
 *  Tailscale). Opened at a .ts.net address, it starts with the code. */
export default function Login({ onLogin }: { onLogin: () => void }) {
  const onPhone = window.location.hostname.endsWith('.ts.net')
  const [useCode, setUseCode] = useState(onPhone)
  const [value, setValue] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await post('/session', useCode ? { code: value } : { token: value })
      onLogin()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach crm serve')
    } finally {
      setBusy(false)
    }
  }

  function switchTo(code: boolean) {
    setUseCode(code)
    setValue('')
    setError(null)
  }

  return (
    <main className="page narrow">
      <h1>personal-crm</h1>
      <form className="card stack" onSubmit={submit}>
        {useCode ? (
          <>
            <label htmlFor="code">Pairing code</label>
            <input id="code" autoComplete="one-time-code" autoCapitalize="characters" autoCorrect="off"
              spellCheck={false} autoFocus value={value} onChange={(e) => setValue(e.target.value)}
              placeholder="ABCD-2345" className="code-input" />
            <p className="muted small">
              On the Mac: Settings → Phone → <strong>Make a pairing code</strong> (or <code>crm phone pair</code>).
              It works once, for 10 minutes. You stay logged in for 30 days.
            </p>
          </>
        ) : (
          <>
            <label htmlFor="token">API token</label>
            <input id="token" type="password" autoComplete="off" autoFocus value={value}
              onChange={(e) => setValue(e.target.value)} placeholder="Paste the output of crm api-token" />
            <p className="muted small">
              Quicker: run <code>crm open</code> in Terminal, or click the menu bar icon, and the app
              opens already logged in. Or run <code>crm api-token</code> and paste it here. You stay
              logged in for 30 days.
            </p>
          </>
        )}
        {error && <p className="error">{error}</p>}
        <button className="primary" disabled={busy || !value.trim()}>Log in</button>
        <button type="button" className="link small" onClick={() => switchTo(!useCode)}>
          {useCode ? 'Use the API token instead' : 'On your phone? Use a pairing code'}</button>
      </form>
    </main>
  )
}
