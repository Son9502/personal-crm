import { useEffect, useState } from 'react'
import { ApiError, get, post } from '../api.ts'
import type { BulkResult, Holiday, Source, Tag } from '../types.ts'
import { fmtDay } from '../prefs.ts'

type Action = 'approve' | 'skip'

export default function BulkPanel({ onDone }: { onDone: () => void }) {
  const [holidays, setHolidays] = useState<Holiday[]>([])
  const [tags, setTags] = useState<Tag[]>([])
  const [action, setAction] = useState<Action>('approve')
  const [holiday, setHoliday] = useState('')
  const [tag, setTag] = useState('')
  const [source, setSource] = useState<Source | ''>('')
  const [includeFlagged, setIncludeFlagged] = useState(false)
  const [preview, setPreview] = useState<BulkResult | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    get<Holiday[]>('/holidays').then(setHolidays).catch(() => {})
    get<Tag[]>('/tags').then(setTags).catch(() => {})
  }, [])

  // Any change to the filters makes an old preview wrong.
  function change<T>(set: (v: T) => void) {
    return (v: T) => { set(v); setPreview(null) }
  }

  const filters = {
    action,
    holiday: holiday || null,
    tag: tag || null,
    source: source || null,
    include_flagged: includeFlagged,
  }

  async function send(isPreview: boolean) {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const result = await post<BulkResult>('/outbox/bulk', { ...filters, preview: isPreview })
      if (isPreview) {
        setPreview(result)
      } else {
        setPreview(null)
        setMessage(`${action === 'approve' ? 'Approved' : 'Skipped'} ${result.changed} message(s).`)
        onDone()
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  const verb = action === 'approve' ? 'Approve' : 'Skip'

  return (
    <section className="card stack">
      <h2>Bulk {action}</h2>
      <div className="filters">
        <div className="field">
          <label htmlFor="bulk-action">Action</label>
          <select id="bulk-action" value={action} onChange={(e) => change(setAction)(e.target.value as Action)}>
            <option value="approve">Approve drafts</option>
            <option value="skip">Skip (drafts, approved, failed)</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="bulk-holiday">Holiday</label>
          <select id="bulk-holiday" value={holiday} onChange={(e) => change(setHoliday)(e.target.value)}>
            <option value="">Any</option>
            {holidays.map((h) => <option key={h.id} value={h.name}>{h.name}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="bulk-tag">Tag</label>
          <select id="bulk-tag" value={tag} onChange={(e) => change(setTag)(e.target.value)}>
            <option value="">Any</option>
            {tags.map((t) => <option key={t.id} value={t.name}>{t.name} ({t.members})</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="bulk-source">Source</label>
          <select id="bulk-source" value={source} onChange={(e) => change(setSource)(e.target.value as Source | '')}>
            <option value="">Any</option>
            <option value="personal">personal</option>
            <option value="tag">tag</option>
            <option value="pool">pool</option>
            <option value="default">default</option>
          </select>
        </div>
        {action === 'approve' && (
          <label className="check">
            <input type="checkbox" checked={includeFlagged}
              onChange={(e) => change(setIncludeFlagged)(e.target.checked)} />
            Include flagged (⚑) drafts
          </label>
        )}
      </div>

      {error && <p className="error">{error}</p>}
      {message && <p className="ok">{message}</p>}

      {preview && (
        <div className="stack">
          {preview.matched.length === 0
            ? <p className="muted">Nothing matches.</p>
            : (
              <ul className="preview">
                {preview.matched.map((r) => (
                  <li key={r.id}>#{r.id} {fmtDay(r.send_on)} <strong>{r.name}</strong> · {r.label}
                    <span className="muted"> — {r.body}</span></li>
                ))}
              </ul>
            )}
          {preview.left_out.length > 0 && (
            <p className="note">
              Left out because they're flagged (⚑): {preview.left_out.map((r) =>
                `#${r.id} ${r.name}`).join(', ')}. Review them one by one, or tick
              “Include flagged”.
            </p>
          )}
        </div>
      )}

      <div className="actions">
        <button disabled={busy} onClick={() => send(true)}>Preview</button>
        <button className={action === 'approve' ? 'primary' : 'danger'}
          disabled={busy || !preview || preview.matched.length === 0}
          onClick={() => send(false)}>
          {verb} {preview ? preview.matched.length : ''} message(s)
        </button>
      </div>
    </section>
  )
}
