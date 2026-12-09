import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { get, post } from '../api.ts'
import type { ZoneFillPlan } from '../types.ts'
import { useAction } from '../useAction.ts'

/** People abroad with no time zone get messages at your time, which can be the middle of
 *  the night there. Where their number's country has one time zone, offer to set it for
 *  everyone at once (you pick who); list the rest to set on their page. Shows nothing
 *  when there's nobody. */
export default function ZoneFill() {
  const [plan, setPlan] = useState<ZoneFillPlan | null>(null)
  const [open, setOpen] = useState(false)
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [flash, setFlash] = useState<string | null>(null)
  const act = useAction()

  async function load() {
    const p = await get<ZoneFillPlan>('/time-zones/fill').catch(() => null)
    setPlan(p)
    setPicked(new Set(p?.fill.map((r) => r.id)))
  }
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [])

  async function apply() {
    const done = await act.run(() => post<{ set: number }>('/time-zones/fill', { ids: [...picked] }))
    if (done) {
      setFlash(`Set ${done.set} time zone${done.set === 1 ? '' : 's'}. Their messages now go at their time.`)
      setOpen(false)
      void load()
    }
  }

  function toggle(id: number) {
    const next = new Set(picked)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setPicked(next)
  }

  if (flash && plan && !plan.fill.length && !plan.choose.length) {
    return <p className="ok" role="status">{flash}</p>
  }
  if (!plan || (!plan.fill.length && !plan.choose.length)) return null
  const n = plan.fill.length

  return (
    <section className="card stack section-gap">
      {flash && <p className="ok" role="status">{flash}</p>}
      {n > 0 && (
        <div className="section-head">
          <p>
            <strong>{n} {n === 1 ? 'person' : 'people'} abroad</strong> {n === 1 ? 'has' : 'have'} no time
            zone, so they get messages at your time. That can be the middle of the night there.
          </p>
          {!open && <button onClick={() => setOpen(true)}>Review and set</button>}
        </div>
      )}
      {open && (
        <>
          <ul className="plain stack">
            {plan.fill.map((r) => (
              <li key={r.id}>
                <label className="check">
                  <input type="checkbox" checked={picked.has(r.id)} disabled={act.busy}
                    onChange={() => toggle(r.id)} />
                  <Link to={`/contacts/${r.id}`}>{r.name}</Link>
                  <span className="muted small"> · {r.handle} · {r.country} → {r.label}</span>
                </label>
              </li>
            ))}
          </ul>
          {act.error && <p className="error">{act.error}</p>}
          <div className="actions">
            <button className="primary" disabled={act.busy || picked.size === 0} onClick={apply}>
              Set {picked.size} time zone{picked.size === 1 ? '' : 's'}
            </button>
            <button disabled={act.busy} onClick={() => setOpen(false)}>Cancel</button>
          </div>
        </>
      )}
      {plan.choose.length > 0 && (
        <p className="small">
          <span className="muted">Their country has several time zones, so pick theirs on their page: </span>
          {plan.choose.map((r, i) => (
            <span key={r.id}>{i > 0 && ', '}<Link to={`/contacts/${r.id}`}>{r.name}</Link>
              <span className="muted"> ({r.country})</span></span>
          ))}
        </p>
      )}
    </section>
  )
}
