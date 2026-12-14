import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import { fmtDay, fmtUtcDay } from '../prefs.ts'
import { useAction } from '../useAction.ts'

interface ArchiveRow { contact_id: number; name: string; last_contact: string | null; protected: boolean; months: number }
interface AddRow { handle: string; sent: number; received: number; rising: boolean; hints: string[] }
interface Archived { id: number; name: string; handle: string; archived_at: string }
interface Tidy { made_on: string | null; archive: ArchiveRow[]; add: AddRow[]; archived: Archived[]; problem?: string | null }

/** The monthly tidy-up: archive people you've lost touch with, add people you talk to. */
export default function Suggestions() {
  const [data, setData] = useState<Tidy | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [names, setNames] = useState<Record<string, string>>({})
  const act = useAction()

  const load = useCallback(() => {
    get<Tidy>('/tidy').then((d) => { setData(d); setError(null) })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load'))
  }, [])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { load() }, [load])

  async function step(action: () => Promise<unknown>, message: string) {
    if (await act.run(action)) { setFlash(message); load() }
  }

  async function refresh() {
    const d = await act.run(() => post<Tidy>('/tidy/refresh'))
    if (d) { setData(d); setFlash(d.problem ? `Made, but ${d.problem}.` : 'Made this month’s suggestions.') }
  }

  async function lookUp() {
    const found = await act.run(() => post<Record<string, string>>('/tidy/names'))
    if (found) {
      setNames((prev) => ({ ...found, ...prev }))
      setFlash(Object.keys(found).length ? `Found ${Object.keys(found).length} name(s) in Contacts.` : 'None of them are in Contacts.')
    }
  }

  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Suggestions</h1>
          <p className="muted">Once a month: people you’ve lost touch with (archive them?) and people you talk to who
            aren’t contacts (add them?). Archiving keeps everything; nothing is removed.</p>
        </div>
        <div className="actions">
          <button disabled={act.busy} onClick={refresh}>Check now</button>
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}
      {data && data.made_on === null && (
        <p className="muted">No suggestions yet: the first daily run of each month makes them, or Check now.</p>
      )}
      {data?.made_on && <p className="muted small">From {fmtDay(data.made_on)}. Cutoffs: <Link to="/settings?section=tidy-up">Settings</Link> →
        Tidy-up.</p>}

      {data && data.archive.length > 0 && (
        <section className="card stack section-gap">
          <h2>Archive? <span className="count">{data.archive.length}</span></h2>
          <p className="muted small">No drafts or reach-out reminders for them after this, and they’re out of lists
            and reports. Their history stays, and Unarchive brings them back.</p>
          <ul className="plain-list">
            {data.archive.map((r) => (
              <li key={r.contact_id} className="suggestion">
                <div>
                  <Link to={`/contacts/${r.contact_id}`}><strong>{r.name}</strong></Link>
                  {r.protected && <span className="badge" title="Has a birthday or anniversary, or a protected tag">protected</span>}
                  <div className="muted small">{r.last_contact ? `Last in touch ${fmtUtcDay(r.last_contact)}` : 'Never in touch'}
                    {' '}· over {r.months >= 12 && r.months % 12 === 0 ? `${r.months / 12} year(s)` : `${r.months} months`}</div>
                </div>
                <div className="actions">
                  <button disabled={act.busy} onClick={() => step(() => post(`/contacts/${r.contact_id}/archive`), `Archived ${r.name}.`)}>Archive</button>
                  <button disabled={act.busy} onClick={() => step(() => post(`/tidy/keep/${r.contact_id}`), `Keeping ${r.name}.`)}>Keep</button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data && data.add.length > 0 && (
        <section className="card stack section-gap">
          <h2>Add? <span className="count">{data.add.length}</span></h2>
          <p className="muted small">Numbers and emails you’ve been talking to (both ways) that aren’t contacts. From
            Messages counts and dates only, never what was said.</p>
          <p><button disabled={act.busy} onClick={lookUp}>Look up names in the Contacts app</button></p>
          <ul className="plain-list">
            {data.add.map((r) => <AddSuggestion key={r.handle} row={r} name={names[r.handle] ?? ''} busy={act.busy}
              onAdd={(name) => step(() => post('/tidy/add', { handle: r.handle, name }), `Added ${name}.`)}
              onNot={() => step(() => post('/tidy/not', { handle: r.handle }), `Won’t suggest ${r.handle} again.`)} />)}
          </ul>
        </section>
      )}

      {data?.made_on && !data.archive.length && !data.add.length && <p className="muted empty">Nothing to tidy this month.</p>}

      {data && data.archived.length > 0 && (
        <details className="card section-gap">
          <summary>Archived ({data.archived.length})</summary>
          <ul className="plain-list">
            {data.archived.map((a) => (
              <li key={a.id} className="suggestion">
                <div><Link to={`/contacts/${a.id}`}>{a.name}</Link>
                  <span className="muted small"> · archived {fmtUtcDay(a.archived_at)}</span></div>
                <button disabled={act.busy} onClick={() => step(() => post(`/contacts/${a.id}/unarchive`), `${a.name} is back.`)}>
                  Unarchive</button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </main>
  )
}

function AddSuggestion({ row, name, busy, onAdd, onNot }: {
  row: AddRow; name: string; busy: boolean; onAdd: (name: string) => void; onNot: () => void
}) {
  const [typed, setTyped] = useState<string | null>(null)
  const value = typed ?? name
  return (
    <li className="suggestion">
      <div>
        <strong>{row.handle}</strong>
        <div className="muted small">{row.sent} sent, {row.received} received in the last 3 months
          {row.rising && ' · more than before'}{row.hints.length > 0 && <> · {row.hints.join('; ')}</>}</div>
      </div>
      <form className="actions" onSubmit={(e) => { e.preventDefault(); if (value.trim()) onAdd(value.trim()) }}>
        <input aria-label={`Name for ${row.handle}`} placeholder="Their name" value={value}
          onChange={(e) => setTyped(e.target.value)} />
        <button className="primary" disabled={busy || !value.trim()}>Add</button>
        <button type="button" disabled={busy} onClick={onNot}>Not this one</button>
      </form>
    </li>
  )
}
