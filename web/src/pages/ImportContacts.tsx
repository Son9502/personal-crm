import { useContext, useEffect, useMemo, useRef, useState, type ChangeEvent } from 'react'
import { Link } from 'react-router'
import { ApiError, post } from '../api.ts'
import { splitTags } from '../format.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'
import { fmtUtcDay } from '../prefs.ts'
import { PrefsContext } from '../prefsContext.ts'
import PhotosFromContacts from '../components/PhotosFromContacts.tsx'
import WhatsAppSwitch from '../components/WhatsAppSwitch.tsx'

/** One card from the vCard file, as the preview describes it. */
interface Card {
  index: number
  name: string
  nickname: string | null
  handle: string | null
  other_handles: string[]
  birthday: string | null
  anniversary: string | null
  groups: string[]
  contact: { id: number; name: string } | null
  status: 'new' | 'update' | 'same' | 'skip'
  changes: string[]
  reason: string | null
  last_messaged: string | null
}

interface Preview {
  total: number
  shown: number
  counts: Record<Card['status'], number>
  cards: Card[]
}

interface Result {
  added: { id: number; name: string }[]
  updated: { id: number; name: string; changes: string[] }[]
  skipped: string[]
  errors: string[]
  sync_note: string | null
}

const importable = (c: Card) => c.status === 'new' || c.status === 'update'

export default function ImportContacts() {
  const [fileName, setFileName] = useState('')
  const [text, setText] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [withBirthday, setWithBirthday] = useState(false)
  const [who, setWho] = useState<'all' | 'new' | 'existing'>('all')
  const [months, setMonths] = useState(0)  // 0 = anyone
  const [plan, setPlan] = useState<Preview | null>(null)
  const [picked, setPicked] = useState<Set<number>>(new Set())
  // Start with everyone ticked, or no one (Settings → Lists, or the choice above the list).
  const { info: prefsInfo, save: savePrefs } = useContext(PrefsContext)
  const startTicked = prefsInfo?.values.import_ticked === 'none' ? 'none' : 'all'
  const startRef = useRef(startTicked)
  useEffect(() => { startRef.current = startTicked }, [startTicked])
  const [tagText, setTagText] = useState('')
  const [groupsAsTags, setGroupsAsTags] = useState(false)
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState<string | null>(null)
  const importing = useAction()
  const reading = useAction()

  function choose(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    setFileName(file.name)
    setResult(null)
    file.text().then(setText).catch(() => setError('Could not read that file'))
  }

  async function fromContactsApp() {
    setResult(null)
    const got = await reading.run(() => post<{ text: string; count: number }>('/import/mac-contacts'))
    if (got) {
      setFileName(`the Contacts app (${got.count} card${got.count === 1 ? '' : 's'})`)
      setText(got.text)
    }
  }

  // Preview again whenever the file or a filter changes; tick every importable card.
  useEffect(() => {
    if (text === null) return
    const timer = setTimeout(() => {
      post<Preview>('/import/vcard/preview', {
        text, name: name.trim() || null, with_birthday: withBirthday, months: months || null,
        who,
      })
        .then((p) => {
          setPlan(p)
          setPicked(new Set(startRef.current === 'all' ? p.cards.filter(importable).map((c) => c.index) : []))
          setError(null)
        })
        .catch((err) => { setPlan(null); setError(err instanceof ApiError ? err.message : 'Preview failed') })
    }, 250)
    return () => clearTimeout(timer)
  }, [text, name, withBirthday, months, who])

  const pagedCards = usePaged(plan?.cards ?? [], 'import', `${text?.length}|${name}|${withBirthday}|${months}|${who}`)
  const choosable = useMemo(() => (plan?.cards ?? []).filter(importable), [plan])
  const newCount = choosable.filter((c) => c.status === 'new' && picked.has(c.index)).length
  const updateCount = choosable.filter((c) => c.status === 'update' && picked.has(c.index)).length

  function toggle(index: number, on: boolean) {
    setPicked((prev) => {
      const next = new Set(prev)
      if (on) next.add(index)
      else next.delete(index)
      return next
    })
  }

  async function runImport() {
    if (!text || picked.size === 0) return
    if (!window.confirm(`Add ${newCount} new contact(s) and fill in ${updateCount}?`)) return
    const done = await importing.run(() => post<Result>('/import/vcard', {
      text, indexes: [...picked], tags: splitTags(tagText), groups_as_tags: groupsAsTags,
    }))
    if (done) {
      setResult(done)
      setPlan(null)
      setText(null)
      setFileName('')
    }
  }

  return (
    <main className="page wide">
      <p className="small"><Link to="/contacts">← All contacts</Link></p>
      <h1>Import contacts</h1>
      <p className="muted">
        Straight from the Contacts app on this Mac, or from a vCard file (.vcf). Nothing is added until you
        press Import, and nothing you already have is overwritten: people you already have only get a missing
        birthday, anniversary, nickname or number. Who: everyone, only people you don’t have yet, or only
        people you already have (to fill in their birthdays without adding anyone).
      </p>

      <details className="card small">
        <summary>How to get a .vcf file</summary>
        <ul>
          <li><strong>Apple Contacts (Mac):</strong> select people (or click All Contacts and press
            Cmd+A), then File → Export → Export vCard.</li>
          <li><strong>iPhone:</strong> easiest from the Mac's Contacts app if you use iCloud
            contacts; otherwise share a contact and save it to Files.</li>
          <li><strong>Google Contacts:</strong> select people (or none for everyone) → Export → vCard.</li>
          <li><strong>Outlook / Android:</strong> export or share contacts as vCard.</li>
        </ul>
        <p className="muted">Photos, addresses and notes in the file are ignored: photos come from the Contacts app
          (below).</p>
      </details>

      {result && (
        <section className="card stack section-gap" role="status">
          <h2>Imported</h2>
          <p className="ok">
            Added {result.added.length}, filled in {result.updated.length}
            {result.skipped.length ? `, skipped ${result.skipped.length}` : ''}.
          </p>
          {result.added.length > 0 && (
            <p className="small">New: {result.added.map((a, i) => (
              <span key={a.id}>{i > 0 && ', '}<Link to={`/contacts/${a.id}`}>{a.name}</Link></span>))}</p>
          )}
          {result.errors.map((e) => <p key={e} className="error small">{e}</p>)}
          {result.sync_note
            ? <p className="note small">Their activity isn't counted yet: {result.sync_note}.</p>
            : (result.added.length > 0 || result.updated.length > 0) &&
              <p className="muted small">Their message history is already counted in Report, and
                iMessage or SMS is picked for each from it (people you've never messaged start on iMessage).</p>}
          <p className="muted small">Next: check new people's birthdays on their pages, then
            Drafts → Check for new drafts.</p>
        </section>
      )}
      {result && <WhatsAppSwitch key={result.added.map((a) => a.id).join(',')} />}

      <section className="card stack section-gap">
        <div className="filters">
          <div className="field">
            <span className="label-text">From this Mac</span>
            <button onClick={fromContactsApp} disabled={reading.busy}>
              {reading.busy ? 'Reading Contacts…' : 'Read the Contacts app'}</button>
          </div>
          <div className="field">
            <label htmlFor="vcf">Or a vCard file</label>
            <input id="vcf" type="file" accept=".vcf,text/vcard,text/x-vcard" onChange={choose} />
          </div>
        </div>
        {reading.error && <p className="error">{reading.error}</p>}
        {fileName
          ? <span className="muted small">Reading from {fileName}.</span>
          : <span className="muted small">The Contacts app: macOS asks once to allow it, and only names, nicknames,
            numbers, emails, birthdays, anniversaries and groups are read (never notes or addresses). Nothing
            leaves this Mac.</span>}

        {text !== null && (
          <div className="filters">
            <div className="field grow">
              <label htmlFor="imp-name">Name contains</label>
              <input id="imp-name" type="search" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="imp-who">Who</label>
              <select id="imp-who" value={who} onChange={(e) => setWho(e.target.value as typeof who)}>
                <option value="all">Everyone</option>
                <option value="new">Only people I don’t have yet</option>
                <option value="existing">Only people I already have</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="imp-months">Messaged in</label>
              <select id="imp-months" value={months} onChange={(e) => setMonths(Number(e.target.value))}>
                <option value={0}>Any time (everyone)</option>
                <option value={1}>This month</option>
                <option value={3}>The last 3 months</option>
                <option value={6}>The last 6 months</option>
                <option value={12}>The last 12 months</option>
              </select>
            </div>
            <label className="check"><input type="checkbox" checked={withBirthday}
              onChange={(e) => setWithBirthday(e.target.checked)} />Only people with a birthday</label>

          </div>
        )}
        {error && <p className="error">{error}</p>}
      </section>

      {plan && (
        <section className="card stack section-gap">
          <p className="small">
            {plan.total} card(s){plan.shown !== plan.total && `, ${plan.shown} match`}:{' '}
            <strong>{plan.counts.new}</strong> new, <strong>{plan.counts.update}</strong> to fill in,{' '}
            {plan.counts.same} already here, {plan.counts.skip} skipped.
          </p>
          {choosable.length > 0 && (
            <div className="actions small">
              <button className="link" onClick={() => setPicked(new Set(choosable.map((c) => c.index)))}>
                Select all</button>
              <button className="link" onClick={() => setPicked(new Set())}>Select none</button>
              <span className="muted">· Start with</span>
              <select aria-label="Start with" value={startTicked} onChange={(e) => {
                const value = e.target.value
                setPicked(new Set(value === 'all' ? choosable.map((c) => c.index) : []))
                void savePrefs({ import_ticked: value })
              }}>
                <option value="all">everyone ticked</option>
                <option value="none">no one ticked</option>
              </select>
            </div>
          )}
          <Pager paged={pagedCards} noun="cards" />
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr><th aria-label="Import"></th><th>Name</th><th>Number / email</th><th>Birthday</th>
                  <th>What happens</th>{months > 0 && <th>Last messaged</th>}</tr>
              </thead>
              <tbody>
                {pagedCards.rows.map((c) => (
                  <tr key={c.index} className={importable(c) ? '' : 'quiet'}>
                    <td>
                      <input type="checkbox" aria-label={`Import ${c.name}`} disabled={!importable(c)}
                        checked={picked.has(c.index)} onChange={(e) => toggle(c.index, e.target.checked)} />
                    </td>
                    <td>{c.name}{c.nickname && <span className="muted"> ({c.nickname})</span>}</td>
                    <td className="muted">{c.handle ?? '—'}
                      {c.other_handles.length > 0 && <span title={c.other_handles.join(', ')}> +{c.other_handles.length}</span>}
                    </td>
                    <td className="muted">{c.birthday ?? '—'}</td>
                    <td>
                      {c.status === 'new' && <span className="badge">new</span>}
                      {c.status === 'update' && (
                        <span>fills in {c.changes.join(', ')} for{' '}
                          <Link to={`/contacts/${c.contact!.id}`}>{c.contact!.name}</Link></span>
                      )}
                      {c.status === 'same' && <span className="muted">already here as {c.contact!.name}</span>}
                      {c.status === 'skip' && <span className="muted">skipped: {c.reason}</span>}
                    </td>
                    {months > 0 && <td className="muted">{fmtUtcDay(c.last_messaged, '—')}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {plan.cards.length === 0 && <p className="muted">Nobody matches.</p>}
          <Pager paged={pagedCards} noun="cards" />

          {choosable.length > 0 && (
            <>
              <div className="filters">
                <div className="field grow">
                  <label htmlFor="imp-tags">Tag everyone imported (optional, comma-separated)</label>
                  <input id="imp-tags" value={tagText} onChange={(e) => setTagText(e.target.value)}
                    placeholder="imported, family" />
                </div>
                <label className="check"><input type="checkbox" checked={groupsAsTags}
                  onChange={(e) => setGroupsAsTags(e.target.checked)} />Turn their Contacts groups into tags</label>
              </div>
              {importing.error && <p className="error">{importing.error}</p>}
              <div className="actions">
                <button className="primary" disabled={importing.busy || picked.size === 0} onClick={runImport}>
                  Import {picked.size} ({newCount} new, {updateCount} to fill in)
                </button>
              </div>
            </>
          )}
        </section>
      )}
      <PhotosFromContacts />
    </main>
  )
}
