import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { get, post } from '../api.ts'
import type { WhatsAppSuggestion } from '../types.ts'
import { useAction } from '../useAction.ts'

/** People you mostly talk to on WhatsApp but whose messages still go through Messages:
 *  offer to switch them to one-tap WhatsApp sends (you pick who), or keep them on Messages
 *  for good. Shows nothing when there's nobody. On Contacts, and after an import. */
export default function WhatsAppSwitch() {
  const [rows, setRows] = useState<WhatsAppSuggestion[] | null>(null)
  const [open, setOpen] = useState(false)
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [flash, setFlash] = useState<string | null>(null)
  const act = useAction()

  async function load() {
    const r = await get<WhatsAppSuggestion[]>('/whatsapp/suggestions').catch(() => null)
    setRows(r)
    setPicked(new Set(r?.map((x) => x.id)))
  }
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [])

  async function switchPicked() {
    const done = await act.run(() => post<{ switched: number }>('/whatsapp/suggestions/switch', { ids: [...picked] }))
    if (done) {
      setFlash(`${done.switched} now on WhatsApp: their approved messages wait for you to tap and send.`)
      setOpen(false)
      void load()
    }
  }

  async function keepOthers() {
    const others = (rows ?? []).filter((r) => !picked.has(r.id)).map((r) => r.id)
    const done = await act.run(() => post<{ kept: number }>('/whatsapp/suggestions/keep', { ids: others }))
    if (done) {
      setFlash(`Kept ${done.kept} on Messages. WhatsApp won't be suggested for them again.`)
      void load()
    }
  }

  function toggle(id: number) {
    const next = new Set(picked)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setPicked(next)
  }

  if (flash && rows && !rows.length) return <p className="ok" role="status">{flash}</p>
  if (!rows || !rows.length) return null
  const n = rows.length
  const unpicked = n - picked.size

  return (
    <section className="card stack section-gap" aria-label="Mostly on WhatsApp">
      {flash && <p className="ok" role="status">{flash}</p>}
      <div className="section-head">
        <p>
          <strong>{n} {n === 1 ? 'person' : 'people'}</strong> you mostly talk to on WhatsApp{' '}
          {n === 1 ? 'is' : 'are'} still sent messages through Messages.
        </p>
        {!open && <button onClick={() => setOpen(true)}>Review</button>}
      </div>
      {open && (
        <>
          <ul className="plain stack">
            {rows.map((r) => (
              <li key={r.id}>
                <label className="check">
                  <input type="checkbox" checked={picked.has(r.id)} disabled={act.busy}
                    onChange={() => toggle(r.id)} />
                  <Link to={`/contacts/${r.id}`}>{r.name}</Link>
                  <span className="muted small"> · WhatsApp {r.whatsapp} · Messages {r.messages} (last 12 months)</span>
                </label>
              </li>
            ))}
          </ul>
          <p className="muted small">On WhatsApp, approved messages wait for you to tap and send (WhatsApp
            can't be sent from automatically).</p>
          {act.error && <p className="error">{act.error}</p>}
          <div className="actions">
            <button className="primary" disabled={act.busy || picked.size === 0} onClick={switchPicked}>
              Send {picked.size} on WhatsApp
            </button>
            {unpicked > 0 && (
              <button disabled={act.busy} onClick={keepOthers}>
                Keep the other {unpicked} on Messages
              </button>
            )}
            <button disabled={act.busy} onClick={() => setOpen(false)}>Cancel</button>
          </div>
        </>
      )}
    </section>
  )
}
