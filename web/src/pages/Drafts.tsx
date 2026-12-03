import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError, get, post } from '../api.ts'
import BulkPanel from '../components/BulkPanel.tsx'
import DraftCard from '../components/DraftCard.tsx'
import type { OutboxItem, PlanResult, Status } from '../types.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'

const TABS: { key: string; label: string; statuses: Status[]; match?: (i: OutboxItem) => boolean }[] = [
  { key: 'review', label: 'To review', statuses: ['draft'] },
  { key: 'approved', label: 'Approved', statuses: ['approved'] },
  // One-tap send: approved WhatsApp messages whose day has come, for you to send.
  { key: 'whatsapp', label: 'WhatsApp', statuses: ['approved'], match: (i) => Boolean(i.whatsapp?.due) },
  { key: 'attention', label: 'Needs attention', statuses: ['failed', 'unknown'] },
  { key: 'sent', label: 'Sent', statuses: ['sent'] },
  { key: 'skipped', label: 'Skipped', statuses: ['skipped'] },
]

export default function Drafts() {
  // The tab is in the URL (?tab=attention), so a link (e.g. from the menu bar icon) can open it.
  const [params, setParams] = useSearchParams()
  const tab = TABS.find((t) => t.key === params.get('tab')) ?? TABS[0]
  const setTab = (t: (typeof TABS)[number]) =>
    setParams(t === TABS[0] ? {} : { tab: t.key }, { replace: true })
  const [items, setItems] = useState<OutboxItem[] | null>(null)
  const [counts, setCounts] = useState<Record<string, number>>({})
  const [error, setError] = useState<string | null>(null)
  const [planMsg, setPlanMsg] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [warnings, setWarnings] = useState<string[]>([])
  const [showBulk, setShowBulk] = useState(false)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const all = await get<OutboxItem[]>('/outbox')
      setError(null)
      const next: Record<string, number> = {}
      const inTab = (t: (typeof TABS)[number], i: OutboxItem) => t.statuses.includes(i.status) && (!t.match || t.match(i))
      for (const t of TABS) next[t.key] = all.filter((i) => inTab(t, i)).length
      setCounts(next)
      const shown = all.filter((i) => inTab(tab, i))
      // Newest first for history, soonest first for what's still to send.
      if (tab.key === 'sent' || tab.key === 'skipped') shown.reverse()
      setItems(shown)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load the outbox')
    }
  }, [tab])

  // Fetching on mount and on tab change; state is only set once the request finishes.
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  async function plan() {
    setBusy(true)
    setPlanMsg(null)
    try {
      const result = await post<PlanResult>('/plan')
      setPlanMsg(result.created.length
        ? `${result.created.length} new draft(s).`
        : 'No new drafts: nothing new is inside its lead days.')
      setWarnings(result.warnings)
      await load()
    } catch (err) {
      setPlanMsg(err instanceof ApiError ? err.message : 'Planning failed')
    } finally {
      setBusy(false)
    }
  }

  const paged = usePaged(items ?? [], 'drafts', tab.key)

  return (
    <main className="page">
      <div className="page-head">
        <h1>Drafts</h1>
        <div className="actions">
          <button onClick={() => setShowBulk((v) => !v)}>
            {showBulk ? 'Hide bulk' : 'Bulk approve / skip'}
          </button>
          <button className="primary" disabled={busy} onClick={plan}>Check for new drafts</button>
        </div>
      </div>

      {planMsg && <p className="ok">{planMsg}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}
      {warnings.map((w) => <p key={w} className="note">! {w}</p>)}
      {showBulk && <BulkPanel onDone={load} />}

      <div className="tabs" role="tablist">
        {TABS.filter((t) => t.key !== 'whatsapp' || counts.whatsapp || t.key === tab.key).map((t) => (
          <button key={t.key} role="tab" aria-selected={t.key === tab.key}
            className={t.key === tab.key ? 'tab active' : 'tab'} onClick={() => setTab(t)}>
            {t.label}{counts[t.key] ? <span className="count">{counts[t.key]}</span> : null}
          </button>
        ))}
      </div>

      {error && <p className="error">{error}</p>}
      {items === null && !error && <p className="muted">Loading…</p>}
      {items?.length === 0 && (
        <p className="muted empty">
          {tab.key === 'review' ? 'Nothing to review. New drafts appear here a few days before each occasion.'
            : tab.key === 'whatsapp' ? 'Nothing to send on WhatsApp today.' : 'Nothing here.'}
        </p>
      )}
      <Pager paged={paged} noun="drafts" />
      <div className="stack">
        {paged.rows.map((item) => <DraftCard key={`${item.id}-${item.status}-${item.body}`} item={item}
          onChanged={(m) => { setFlash(m ?? null); void load() }} />)}
      </div>
      <Pager paged={paged} noun="drafts" />
    </main>
  )
}
