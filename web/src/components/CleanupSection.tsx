import { useCallback, useEffect, useState } from 'react'
import { ApiError, get, post } from '../api.ts'
import { useAction } from '../useAction.ts'

interface Kind { key: string; label: string; help: string; count: number }

/** Settings → Clean up: delete old and unused things in bulk, a kind at a time or several. */
export function CleanupSection() {
  const [kinds, setKinds] = useState<Kind[] | null>(null)
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const act = useAction()

  const load = useCallback(() => {
    get<Kind[]>('/cleanup').then((k) => { setKinds(k); setError(null) })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load'))
  }, [])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { load() }, [load])

  const chosen = (kinds ?? []).filter((k) => picked.has(k.key) && k.count > 0)
  const total = chosen.reduce((n, k) => n + k.count, 0)

  async function remove() {
    const list = chosen.map((k) => `${k.count} ${k.label.toLowerCase()}`).join('\n')
    if (!window.confirm(`Delete these? This can't be undone.\n\n${list}`)) return
    const r = await act.run(() => post<{ deleted: Record<string, number> }>('/cleanup', { keys: chosen.map((k) => k.key) }))
    if (r) {
      const n = Object.values(r.deleted).reduce((a, b) => a + b, 0)
      setFlash(`Deleted ${n}.`)
      setPicked(new Set())
      load()
    }
  }

  return (
    <section className="card stack">
      <h2>Clean up</h2>
      <p className="muted small">Delete old and unused things in bulk. Skipped and draft messages still to come
        are kept: they remember what you decided, and deleted, the next check would draft them again.</p>
      {error && <p className="error">{error}</p>}
      {kinds && (
        <div className="stack">
          {kinds.map((k) => (
            <label key={k.key} className={`check cleanup-row${k.count ? '' : ' muted'}`}>
              <input type="checkbox" disabled={!k.count || act.busy} checked={picked.has(k.key) && k.count > 0}
                onChange={(e) => setPicked((prev) => {
                  const next = new Set(prev)
                  if (e.target.checked) next.add(k.key); else next.delete(k.key)
                  return next
                })} />
              <span><strong>{k.count}</strong> {k.label}<br /><span className="muted small">{k.help}</span></span>
            </label>
          ))}
          <p><button className="danger-quiet" disabled={!total || act.busy} onClick={remove}>
            {total ? `Delete ${total}` : 'Delete'}</button></p>
        </div>
      )}
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}
    </section>
  )
}

/** Settings → Start over: settings back to defaults, every contact deleted, or everything. */
export function StartOverSection({ resetSettings, busy }: { resetSettings: () => void; busy: boolean }) {
  const act = useAction()
  const [flash, setFlash] = useState<string | null>(null)

  function typed(what: string): string | null {
    const answer = window.prompt(`${what}\n\nA copy of the database is made first (still encrypted). Type DELETE to go ahead.`)
    if (answer === null) return null
    if (answer.trim() !== 'DELETE') { window.alert('Cancelled: that wasn\'t DELETE.'); return null }
    return answer.trim()
  }

  async function deleteContacts() {
    const confirm = typed('Delete every contact, with their occasions, messages (sent history too), notes, '
      + 'reminders, family and gift ideas? Holidays, written messages, tags and settings stay.')
    if (!confirm) return
    const r = await act.run(() => post<{ contacts: number; backup: string }>('/contacts/delete-all', { confirm }))
    if (r) setFlash(`Deleted ${r.contacts} contact(s). The copy from before is ${r.backup}.`)
  }

  async function everything() {
    const confirm = typed('Start over with an empty database? Every contact, holiday you added, written message, '
      + 'tag, setting and all history. Phone access goes off and everyone is logged out, this browser too.')
    if (!confirm) return
    const r = await act.run(() => post<{ backup: string }>('/reset', { confirm }))
    if (r) {
      window.alert(`Started over. The old database is ${r.backup}. Log in again (crm open).`)
      window.location.assign('/app/')
    }
  }

  return (
    <section className="card stack">
      <h2>Start over</h2>
      <div className="actions">
        <button className="danger-quiet" onClick={resetSettings} disabled={busy || act.busy}>Reset all settings</button>
        <button className="danger-quiet" onClick={deleteContacts} disabled={busy || act.busy}>Delete all contacts…</button>
        <button className="danger" onClick={everything} disabled={busy || act.busy}>Delete everything…</button>
      </div>
      <p className="muted small">Both deletes ask you to type DELETE, and copy the database first (in
        ~/.personal-crm, still encrypted), so a mistake can be undone by hand. The Keychain key stays.</p>
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}
    </section>
  )
}
