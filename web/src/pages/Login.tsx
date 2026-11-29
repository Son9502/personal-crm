import { useState, type FormEvent } from 'react'
import { ApiError, post } from '../api.ts'

export default function Login({ onLogin }: { onLogin: () => void }) {
  const [token, setToken] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await post('/session', { token })
      onLogin()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach crm serve')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="page narrow">
      <h1>personal-crm</h1>
      <form className="card stack" onSubmit={submit}>
        <label htmlFor="token">API token</label>
        <input id="token" type="password" autoComplete="off" autoFocus value={token}
          onChange={(e) => setToken(e.target.value)} placeholder="Paste the output of crm api-token" />
        <p className="muted small">
          Run <code>crm api-token</code> in Terminal and paste it here. You stay logged in for
          7 days, or until <code>crm serve</code> restarts.
        </p>
        {error && <p className="error">{error}</p>}
        <button className="primary" disabled={busy || !token.trim()}>Log in</button>
      </form>
    </main>
  )
}
