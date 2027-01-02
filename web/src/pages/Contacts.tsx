import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, get, patch, post } from '../api.ts'
import type { Contact, ContactDetail, DueRow, NamedCircle } from '../types.ts'
import Avatar from '../components/Avatar.tsx'
import ChatPicker from '../components/ChatPicker.tsx'
import TagPicker from '../components/TagPicker.tsx'
import { useTagNames } from '../tagNames.ts'
import { enc, gapText, INTERVALS, NUMBER_NAMES } from '../format.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import ZoneFill from '../components/ZoneFill.tsx'
import ZonePicker from '../components/ZonePicker.tsx'
import WhatsAppSwitch from '../components/WhatsAppSwitch.tsx'
import { usePaged } from '../usePaged.ts'
import { fmtUtcDay } from '../prefs.ts'

type Sort = 'name' | 'recent' | 'frequent'
type Show = 'person' | 'group' | 'everyone'

/** Timeframes for the Messages column: the API's days / months parameter, and how to say it. */
const WINDOWS = [
  { key: 'd7', query: 'days=7', label: 'the last 7 days' },
  { key: 'd30', query: 'days=30', label: 'the last 30 days' },
  { key: 'm3', query: 'months=3', label: 'the last 3 months' },
  { key: 'm6', query: 'months=6', label: 'the last 6 months' },
  { key: 'm12', query: 'months=12', label: 'the last 12 months' },
]
const SHOWS: { key: Show; label: string }[] = [
  { key: 'person', label: 'People' }, { key: 'group', label: 'Group chats' }, { key: 'everyone', label: 'Everyone' },
]

/** Where someone stands on reaching out: slipping (due), snoozed, on rhythm, or no rhythm. */
function rhythm(d: DueRow | undefined): { label: string; tone: 'slip' | 'ok' | 'none'; title?: string } {
  if (!d) return { label: 'No rhythm', tone: 'none' }
  const gap = d.every_days ?? d.usual_gap
  const title = gap ? `${d.every_days ? 'Reach out every' : 'Usually every'} ${gapText(gap)}` : undefined
  if (d.due) return { label: 'Slipping', tone: 'slip', title: d.summary ?? title }
  if (d.snoozed_until) return { label: 'Snoozed', tone: 'none', title }
  return { label: 'On rhythm', tone: 'ok', title }
}

function SortHead({ by, label, sort, onSort, right }: {
  by: Sort; label: string; sort: Sort; onSort: (s: Sort) => void; right?: boolean
}) {
  return (
    <th aria-sort={sort === by ? (by === 'name' ? 'ascending' : 'descending') : 'none'} className={right ? 'num' : ''}>
      <button type="button" className={`th-sort${sort === by ? ' on' : ''}`} onClick={() => onSort(by)}>
        {label}{sort === by ? (by === 'name' ? ' ↑' : ' ↓') : ''}</button>
    </th>
  )
}

export default function Contacts() {
  const [contacts, setContacts] = useState<Contact[] | null>(null)
  const [due, setDue] = useState<Map<number, DueRow>>(new Map())
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [tag, setTag] = useState('')
  const [show, setShow] = useState<Show>('everyone')
  const [sort, setSort] = useState<Sort>('name')
  const [windowKey, setWindowKey] = useState('d30')
  const [adding, setAdding] = useState(false)
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [flash, setFlash] = useState<string | null>(null)
  const span = WINDOWS.find((w) => w.key === windowKey) ?? WINDOWS[1]

  const load = useCallback(async () => {
    try {
      const [cs, d] = await Promise.all([get<Contact[]>(`/contacts?${span.query}`), get<DueRow[]>('/due?all=true')])
      setContacts(cs); setDue(new Map(d.map((r) => [r.id, r]))); setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load contacts')
    }
  }, [span.query])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const allTags = useMemo(
    () => [...new Set((contacts ?? []).flatMap((c) => c.tags))].sort((a, b) => a.localeCompare(b)),
    [contacts])

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase()
    const rows = (contacts ?? []).filter((c) =>
      (!tag || c.tags.includes(tag)) && (show === 'everyone' || c.kind === show) &&
      (!q || [c.name, c.nickname, c.handle, c.notes, ...c.tags, ...c.other_handles].some((v) => v?.toLowerCase().includes(q))))
    if (sort === 'recent') {
      rows.sort((a, b) => (b.last_contact ?? '').localeCompare(a.last_contact ?? ''))
    } else if (sort === 'frequent') {  // stable: ties stay alphabetical
      rows.sort((a, b) => b.recent_messages - a.recent_messages)
    }
    rows.sort((a, b) => Number(b.is_me) - Number(a.is_me))   // you first (stable: the rest keep their order)
    return rows
  }, [contacts, query, tag, show, sort])

  const paged = usePaged(shown, 'contacts', `${query}|${tag}|${show}|${sort}|${windowKey}`)
  const allPicked = shown.length > 0 && shown.every((c) => picked.has(c.id))
  const toggle = (id: number) => setPicked((p) => { const n = new Set(p); if (n.has(id)) n.delete(id); else n.add(id); return n })

  return (
    <main className="page page-wide">
      <div className="page-head">
        <h1>Contacts {contacts && <span className="muted head-count">{contacts.length}</span>}</h1>
        <div className="actions">
          <Link className="button-link" to="/contacts/import">Import</Link>
          <Link className="button-link" to="/contacts/duplicates">Duplicates</Link>
          <Link className="button-link" to="/suggestions">Suggestions</Link>
          <button className="primary" onClick={() => setAdding((v) => !v)}>
            {adding ? 'Cancel' : 'New contact'}
          </button>
        </div>
      </div>

      {adding && <AddContact />}
      <ZoneFill />
      <WhatsAppSwitch />

      <div className="filters toolbar ct-filters">
        <div className="field grow">
          <label htmlFor="contact-search">Search</label>
          <input id="contact-search" type="search" value={query} placeholder="Name, number, note or tag"
            onChange={(e) => setQuery(e.target.value)} />
        </div>
        <div className="field">
          <span className="label" id="contact-show">Show</span>
          <div className="seg" role="group" aria-labelledby="contact-show">
            {SHOWS.map((o) => <button key={o.key} type="button" aria-pressed={show === o.key}
              className={show === o.key ? 'on' : ''} onClick={() => setShow(o.key)}>{o.label}</button>)}
          </div>
        </div>
        <div className="field">
          <label htmlFor="contact-tag">Tag</label>
          <select id="contact-tag" value={tag} onChange={(e) => setTag(e.target.value)}>
            <option value="">Any tag</option>
            {allTags.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="contact-window">Messages over</label>
          <select id="contact-window" value={windowKey} onChange={(e) => setWindowKey(e.target.value)}>
            {WINDOWS.map((w) => <option key={w.key} value={w.key}>{w.label.replace('the l', 'L')}</option>)}
          </select>
        </div>
        <div className="field ct-sort-phone">
          <label htmlFor="contact-sort">Sort</label>
          <select id="contact-sort" value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
            <option value="name">Name</option>
            <option value="recent">Last in touch</option>
            <option value="frequent">Most messages</option>
          </select>
        </div>
      </div>

      {error && <p className="error">{error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}
      {contacts === null && !error && <p className="muted">Loading…</p>}
      {contacts?.length === 0 && <p className="muted empty">No contacts yet. Add one above.</p>}
      {contacts && contacts.length > 0 && shown.length === 0 && <p className="muted empty">Nobody matches.</p>}

      {shown.length > 0 && <>
        <Pager paged={paged} noun="contacts" />
        <div className="card table-card">
          <table className="data-table ct-table">
            <thead>
              <tr>
                <th className="ct-check"><input type="checkbox" checked={allPicked}
                  aria-label={allPicked ? 'Unselect everyone shown' : `Select all ${shown.length} shown`}
                  onChange={() => setPicked(allPicked ? new Set() : new Set(shown.map((c) => c.id)))} /></th>
                <SortHead sort={sort} onSort={setSort} by="name" label="Name" />
                <th className="ct-tags">Tags</th>
                <SortHead sort={sort} onSort={setSort} by="recent" label="Last in touch" />
                <th className="ct-rhythm">Rhythm</th>
                <SortHead sort={sort} onSort={setSort} by="frequent" label="Messages" right />
              </tr>
            </thead>
            <tbody>
              {paged.rows.map((c) => {
                const r = rhythm(due.get(c.id))
                return (
                  <tr key={c.id} className={picked.has(c.id) ? 'on' : ''}>
                    <td className="ct-check"><input type="checkbox" checked={picked.has(c.id)}
                      aria-label={`Select ${c.name}`} onChange={() => toggle(c.id)} /></td>
                    <td className="ct-name">
                      <Avatar id={c.id} name={c.name} photoId={c.photo_id} kind={c.kind} size={34} />
                      <div>
                        <Link to={`/contacts/${c.id}`}><strong>{c.name}</strong></Link>
                        {c.nickname && <span className="muted"> ({c.nickname})</span>}
                        {c.is_me && <span className="badge you">you</span>}
                        {c.archived_at && <span className="badge">archived</span>}
                        {!c.is_me && <span className={`pill pill-${r.tone} ct-rhythm-inline`} title={r.title}>{r.label}</span>}
                        <div className="muted small about-line">{c.kind === 'group' ? `Group chat${c.notes ? ` · ${c.notes}` : ''}` : c.notes ?? c.handle}</div>
                      </div>
                    </td>
                    <td className="ct-tags">
                      {c.tags.map((t) => <Link key={t} to={`/tags/${enc(t)}`} className="badge">{t}</Link>)}
                    </td>
                    <td className="ct-last">{fmtUtcDay(c.last_contact)}</td>
                    <td className="ct-rhythm">{c.is_me ? null
                      : <span className={`pill pill-${r.tone}`} title={r.title}>{r.label}</span>}</td>
                    <td className="num ct-msgs" title={`Sent and received in ${span.label}`}>{c.recent_messages}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <Pager paged={paged} noun="contacts" />
        <p className="muted small">Pick people to tag them, set how often to reach out, put them in a circle or set their time zone.</p>
      </>}

      {picked.size > 0 && contacts && (
        <BulkBar contacts={contacts.filter((c) => picked.has(c.id))} tags={allTags}
          onClear={() => setPicked(new Set())}
          onDone={(m) => { setFlash(m); void load() }} />
      )}
    </main>
  )
}

/** The bar along the bottom once people are picked: tag them (or take a tag off), set how
 *  often to reach out, put them in a circle, or give them all one time zone. */
function BulkBar({ contacts, tags, onClear, onDone }: {
  contacts: Contact[]; tags: string[]; onClear: () => void; onDone: (m: string) => void
}) {
  const [what, setWhat] = useState<'' | 'tag' | 'untag' | 'rhythm' | 'circle' | 'zone'>('')
  const [zone, setZone] = useState('')
  const [tagName, setTagName] = useState('')
  const [every, setEvery] = useState('tags')
  const [circle, setCircle] = useState('')
  const [circleName, setCircleName] = useState('')
  const [circles, setCircles] = useState<NamedCircle[]>([])
  const act = useAction()
  const ids = contacts.map((c) => c.id)
  const people = contacts.filter((c) => c.kind === 'person' && !c.is_me)
  const theirTags = [...new Set(contacts.flatMap((c) => c.tags))].sort((a, b) => a.localeCompare(b))
  const n = contacts.length
  const them = n === 1 ? contacts[0].name : `${n} people`
  useEffect(() => { if (what === 'circle') get<NamedCircle[]>('/circles').then(setCircles).catch(() => {}) }, [what])

  async function apply(e: FormEvent) {
    e.preventDefault()
    let msg = ''
    const ok = await act.run(async () => {
      if (what === 'tag') {
        await post(`/tags/${enc(tagName.trim())}/contacts`, { contact_ids: ids })
        msg = `Tagged ${them} ${tagName.trim()}.`
      } else if (what === 'untag') {
        await post(`/tags/${enc(tagName)}/contacts/remove`, { contact_ids: ids })
        msg = `Took ${tagName} off ${them}.`
      } else if (what === 'rhythm') {
        const days = every === 'tags' ? null : Number(every)
        for (const id of ids) await patch(`/contacts/${id}/keep-in-touch`, { every_days: days })
        msg = days === null ? `${them}: going by their tags.` : days === 0 ? `No reach-out reminders for ${them}.`
          : `Reach out to ${them} ${INTERVALS.find(([d]) => d === days)?.[1].toLowerCase()}.`
      } else if (what === 'zone') {
        const r = await post<{ set: number; zone: string | null }>('/contacts/time-zone', { ids, zone })
        msg = r.zone ? `${them}: messages go at their time in ${r.zone}.` : `${them}: no time zone, so your daily run time.`
      } else if (what === 'circle') {
        const pids = people.map((c) => c.id)
        if (circle === 'new') await post('/circles', { name: circleName, contact_ids: pids })
        else await post(`/circles/${circle}/people`, { contact_ids: pids })
        msg = `Put ${pids.length === 1 ? people[0].name : `${pids.length} people`} in ${circle === 'new' ? circleName.trim()
          : circles.find((c) => String(c.id) === circle)?.name}.`
      }
      return true
    })
    if (ok) { setWhat(''); onDone(msg) }
  }

  const ready = what === 'tag' ? Boolean(tagName.trim()) : what === 'untag' ? Boolean(tagName)
    : what === 'rhythm' || what === 'zone' ? true : what === 'circle' ? people.length > 0 && (circle === 'new' ? Boolean(circleName.trim()) : Boolean(circle))
      : false

  return (
    <form className="bulk-bar" onSubmit={apply} aria-label="With the people picked">
      <strong>{n} picked</strong>
      <select aria-label="What to do" value={what} onChange={(e) => { setWhat(e.target.value as typeof what); setTagName('') }}>
        <option value="">Choose what to do…</option>
        <option value="tag">Add a tag</option>
        {theirTags.length > 0 && <option value="untag">Take a tag off</option>}
        <option value="rhythm">Set how often to reach out</option>
        <option value="circle">Put in a circle</option>
        <option value="zone">Set time zone</option>
      </select>
      {what === 'zone' && <ZonePicker id="bulk-zone" label="Time zone" value={zone} onChange={setZone} allowNone />}
      {what === 'tag' && <>
        <input aria-label="Tag" list="bulk-tags" value={tagName} placeholder="family" onChange={(e) => setTagName(e.target.value)} />
        <datalist id="bulk-tags">{tags.map((t) => <option key={t} value={t} />)}</datalist>
      </>}
      {what === 'untag' && (
        <select aria-label="Tag" value={tagName} onChange={(e) => setTagName(e.target.value)}>
          <option value="">Which tag…</option>
          {theirTags.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
      )}
      {what === 'rhythm' && (
        <select aria-label="How often" value={every} onChange={(e) => setEvery(e.target.value)}>
          <option value="tags">Go by their tags</option>
          {INTERVALS.map(([d, l]) => <option key={d} value={d}>{l}</option>)}
          <option value="0">Never remind me</option>
        </select>
      )}
      {what === 'circle' && <>
        <select aria-label="Circle" value={circle} onChange={(e) => setCircle(e.target.value)}>
          <option value="">Which circle…</option>
          {circles.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          <option value="new">New circle…</option>
        </select>
        {circle === 'new' && <input aria-label="Circle name" value={circleName} maxLength={60} placeholder="Uni friends"
          onChange={(e) => setCircleName(e.target.value)} />}
        {people.length < n && <span className="small muted">{people.length ? 'People only: group chats and you are left out.'
          : 'Circles are for people.'}</span>}
      </>}
      {what && <button className="primary" disabled={act.busy || !ready}>Apply</button>}
      <button type="button" className="link" onClick={onClear}>Clear</button>
      {act.error && <span className="error small">{act.error}</span>}
    </form>
  )
}

function AddContact() {
  const navigate = useNavigate()
  const { run, busy, error } = useAction()
  const [name, setName] = useState('')
  const [handle, setHandle] = useState('')
  const [nickname, setNickname] = useState('')
  const [kind, setKind] = useState<'person' | 'group'>('person')
  const [tags, setTags] = useState<string[]>([])
  const allTags = useTagNames()
  const [handleLabel, setHandleLabel] = useState('')

  async function submit(e: FormEvent) {
    e.preventDefault()
    const made = await run(() => post<ContactDetail>('/contacts', {
      name, handle, kind, nickname: nickname || null, tags,
      handle_labels: kind === 'person' && handleLabel.trim() ? { [handle.trim()]: handleLabel.trim() } : {},
    }))
    if (made) navigate(`/contacts/${made.id}`)
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <h2>New contact</h2>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="new-name">Name</label>
          <input id="new-name" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="new-kind">Kind</label>
          <select id="new-kind" value={kind} onChange={(e) => setKind(e.target.value as 'person' | 'group')}>
            <option value="person">Person</option>
            <option value="group">Group chat</option>
          </select>
        </div>
      </div>
      {kind === 'group' && (
        <ChatPicker selected={handle} onPick={(c) => {
          setHandle(c.id)
          if (c.named && !name.trim()) setName(c.name)
        }} />
      )}
      <div className="filters">
        <div className="field grow">
          <label htmlFor="new-handle">{kind === 'group' ? 'Chat id (filled in when you pick a chat)' : 'Phone or email'}</label>
          <input id="new-handle" required value={handle} onChange={(e) => setHandle(e.target.value)}
            placeholder={kind === 'group' ? 'iMessage;+;chat…' : '+12065550100'} />
        </div>
        {kind === 'person' && (
          <div className="field">
            <label htmlFor="new-handle-label">What it is (optional)</label>
            <input id="new-handle-label" list="new-number-names" value={handleLabel} maxLength={30}
              placeholder="Mobile, Home, Work…" onChange={(e) => setHandleLabel(e.target.value)} />
            <datalist id="new-number-names">
              {NUMBER_NAMES.map((n) => <option key={n} value={n} />)}
            </datalist>
          </div>
        )}
        <div className="field">
          <label htmlFor="new-nickname">Nickname (optional)</label>
          <input id="new-nickname" value={nickname} onChange={(e) => setNickname(e.target.value)} />
        </div>
      </div>
      <TagPicker label="Tags (optional)" value={tags} onChange={setTags} options={allTags} />
      {error && <p className="error">{error}</p>}
      <div className="actions">
        <button className="primary" disabled={busy}>Add</button>
      </div>
    </form>
  )
}
