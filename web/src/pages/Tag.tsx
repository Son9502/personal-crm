import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { ApiError, del, get, patch, post } from '../api.ts'
import PeopleChooser from '../components/PeopleChooser.tsx'
import MessagesSection from '../components/MessagesSection.tsx'
import TagStats from '../components/TagStats.tsx'
import ZonePicker from '../components/ZonePicker.tsx'
import { describeChanges, enc, INTERVALS, whenText } from '../format.ts'
import type { Contact, DueRow, Holiday, Tag as TagRow } from '../types.ts'
import { useAction } from '../useAction.ts'
import Pager from '../components/Pager.tsx'
import { usePaged } from '../usePaged.ts'
import { fmtDay } from '../prefs.ts'
import { daysFromToday } from '../dates.ts'

const TABS = [
  { key: 'members', label: 'Members' },
  { key: 'holidays', label: 'Holidays' },
  { key: 'report', label: 'Report' },
] as const
type TabKey = typeof TABS[number]['key']

export default function Tag() {
  const name = useParams().name ?? ''
  const navigate = useNavigate()
  const [tag, setTag] = useState<TagRow | null>(null)
  const [members, setMembers] = useState<{ id: number; name: string }[]>([])
  const [contacts, setContacts] = useState<Contact[]>([])
  const [holidays, setHolidays] = useState<Holiday[]>([])
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [picked, setPicked] = useState<number[]>([])
  const [dropping, setDropping] = useState<number[]>([])   // members ticked to remove
  const [renaming, setRenaming] = useState(false)
  const [newName, setNewName] = useState(name)
  const [due, setDue] = useState<DueRow[]>([])
  const [params, setParams] = useSearchParams()
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([])
  const tab: TabKey = TABS.find((t) => t.key === params.get('tab'))?.key ?? 'members'
  const act = useAction()

  function openTab(key: TabKey) {
    setParams(key === 'members' ? {} : { tab: key }, { replace: true })
  }

  function tabKeys(e: KeyboardEvent, i: number) {   // arrow keys move between tabs
    const next = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1
      : e.key === 'Home' ? 0 : e.key === 'End' ? TABS.length - 1 : null
    if (next === null) return
    e.preventDefault()
    const j = (next + TABS.length) % TABS.length
    openTab(TABS[j].key)
    tabRefs.current[j]?.focus()
  }

  const load = useCallback(async () => {
    try {
      const [all, m, cs, hs] = await Promise.all([
        get<TagRow[]>('/tags'), get<{ id: number; name: string }[]>(`/tags/${enc(name)}/contacts`),
        get<Contact[]>('/contacts'), get<Holiday[]>('/holidays')])
      const row = all.find((t) => t.name.toLowerCase() === name.toLowerCase())
      if (!row) throw new ApiError(404, `No tag '${name}'`)
      setTag(row); setMembers(m); setContacts(cs); setHolidays(hs); setError(null)
      // who in it is due now (not a reason to fail the page)
      get<DueRow[]>(`/due?${new URLSearchParams({ all: 'false', tag: row.name })}`).then(setDue).catch(() => setDue([]))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load this tag')
    }
  }, [name])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const changed = (m: string) => { setFlash(m); void load() }

  async function addMembers(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => post<{ tagged: number; added: number; removed: number; retired: number }>(
      `/tags/${enc(name)}/contacts`, { contact_ids: picked }))
    if (r) { setPicked([]); setAdding(false); changed(`Added ${r.tagged}. ${describeChanges(r)}`) }
  }

  async function removeMember(c: { id: number; name: string }) {
    const r = await act.run(() => del<{ added: number; removed: number; retired: number }>(
      `/tags/${enc(name)}/contacts/${c.id}`))
    if (r) changed(`Removed ${c.name}. ${describeChanges(r)}`)
  }

  async function removeTicked() {
    const n = dropping.length
    if (!window.confirm(`Take ${name} off ${n} ${n === 1 ? 'person' : 'people'}?`)) return
    const r = await act.run(() => post<{ untagged: number; added: number; removed: number; retired: number }>(
      `/tags/${enc(name)}/contacts/remove`, { contact_ids: dropping }))
    if (r) { setDropping([]); changed(`Removed ${r.untagged}. ${describeChanges(r)}`) }
  }

  async function rename(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => patch(`/tags/${enc(name)}`, { name: newName.trim() }))
    if (r) { setRenaming(false); navigate(`/tags/${enc(newName.trim())}`, { replace: true }) }
  }

  async function remove() {
    if (!window.confirm(`Delete the tag ${name}?\n\nIt comes off ${members.length} contact(s), holidays it gave them are taken back (unless they have them another way), and its messages are deleted.`)) return
    const r = await act.run(() => del(`/tags/${enc(name)}`))
    if (r) navigate('/tags')
  }

  const pagedMembers = usePaged(members, 'tag-members')

  if (error && !tag) return <main className="page"><p className="error">{error}</p><Link to="/tags">All tags</Link></main>
  if (!tag) return <main className="page"><p className="muted">Loading…</p></main>

  const memberIds = new Set(members.map((m) => m.id))
  const given = holidays.filter((h) => h.tags.some((t) => t.toLowerCase() === tag.name.toLowerCase()))

  return (
    <main className="page">
      <p className="small"><Link to="/tags">← All tags</Link></p>
      <div className="page-head">
        {renaming ? (
          <form className="filters" onSubmit={rename}>
            <div className="field">
              <label htmlFor="rename">New name</label>
              <input id="rename" required value={newName} onChange={(e) => setNewName(e.target.value)} autoFocus />
            </div>
            <button className="primary" disabled={act.busy}>Rename</button>
            <button type="button" onClick={() => setRenaming(false)}>Cancel</button>
          </form>
        ) : <h1>{tag.name} <span className="id-chip" title="Its id, for crm commands">#{tag.id}</span></h1>}
        {!renaming && (
          <div className="actions">
            <button onClick={() => { setNewName(tag.name); setRenaming(true) }}>Rename</button>
            <button className="danger-quiet" disabled={act.busy} onClick={remove}>Delete</button>
          </div>
        )}
      </div>
      {act.error && <p className="error">{act.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      <p className="muted">
        {members.length} {members.length === 1 ? 'person' : 'people'}
        {tag.every_days ? ` · reach out every ${tag.every_days} days` : ''}
        {' · '}{given.length ? `gives ${given.length} ${given.length === 1 ? 'holiday' : 'holidays'}` : 'no holidays'}
      </p>

      <div className="tabs" role="tablist" aria-label={`About ${tag.name}`}>
        {TABS.map((t, i) => {
          const n = t.key === 'members' ? members.length : t.key === 'holidays' ? given.length : 0
          return (
            <button key={t.key} id={`tab-${t.key}`} role="tab" aria-selected={t.key === tab}
              aria-controls={`panel-${t.key}`} tabIndex={t.key === tab ? 0 : -1}
              ref={(el) => { tabRefs.current[i] = el }}
              className={t.key === tab ? 'tab active' : 'tab'} onClick={() => openTab(t.key)}
              onKeyDown={(e) => tabKeys(e, i)}>
              {t.label}{n ? <span className="count">{n}</span> : null}
            </button>
          )
        })}
      </div>

      <div className="stack" role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === 'members' && (
          <>
            <TagInterval tag={tag} onSaved={changed} />
            {due.length > 0 && (
              <section className="card stack" aria-label="Due now">
                <div className="section-head">
                  <h2>Due now ({due.length})</h2>
                  <Link to={`/reach-out?tag=${enc(tag.name)}`} className="small">Open in Reach out</Link>
                </div>
                <ul className="plain chips">
                  {due.map((r) => (
                    <li key={r.id} className="chip"><Link to={`/contacts/${r.id}`}>{r.name}</Link>
                      {r.overdue_by ? <span className="muted small"> {r.overdue_by}d over</span> : null}</li>
                  ))}
                </ul>
              </section>
            )}
            <section className="card stack">
              <div className="section-head">
                <h2>Members ({members.length})</h2>
                <button onClick={() => setAdding((v) => !v)}>{adding ? 'Cancel' : 'Add people'}</button>
              </div>
              {adding && (
                <form className="stack edit-box" onSubmit={addMembers}>
                  <PeopleChooser contacts={contacts.filter((c) => !memberIds.has(c.id) && !c.is_me)} picked={picked}
                    onChange={setPicked} listKey="tag-add" caption={`Everyone not in ${tag.name} yet`} />
                  <div className="actions"><button className="primary" disabled={act.busy || picked.length === 0}>
                    {picked.length ? `Add ${picked.length} to ${tag.name}` : 'Tick the people to add'}</button></div>
                </form>
              )}
              {members.length === 0 && <p className="muted">Nobody.</p>}
              {members.length > 0 && (
                <div className="actions small">
                  <button className="link" disabled={dropping.length === members.length}
                    onClick={() => setDropping(members.map((m) => m.id))}>Tick everyone</button>
                  <button className="link" disabled={dropping.length === 0} onClick={() => setDropping([])}>Tick no one</button>
                  {dropping.length > 0 && (
                    <button className="danger-quiet" disabled={act.busy} onClick={removeTicked}>
                      Remove {dropping.length} from {tag.name}</button>
                  )}
                </div>
              )}
              <ul className="plain chips">
                {pagedMembers.rows.map((c) => (
                  <li key={c.id} className="chip">
                    <input type="checkbox" aria-label={`Tick ${c.name}`} checked={dropping.includes(c.id)}
                      onChange={(e) => setDropping(e.target.checked ? [...dropping, c.id] : dropping.filter((i) => i !== c.id))} />
                    <Link to={`/contacts/${c.id}`}>{c.name}</Link>
                    <button className="link" disabled={act.busy} aria-label={`Remove ${c.name}`}
                      onClick={() => removeMember(c)}>×</button>
                  </li>
                ))}
              </ul>
              <Pager paged={pagedMembers} noun="members" />
            </section>
            {members.length > 0 && (
              <TagTerms tag={tag.name} ticked={dropping.filter((i) => memberIds.has(i))}
                onSaved={(m) => { setDropping([]); changed(m) }} />
            )}
            {members.length > 0 && (
              <TagZone tag={tag.name} ticked={dropping.filter((i) => memberIds.has(i))}
                onSaved={(m) => { setDropping([]); changed(m) }} />
            )}
          </>
        )}

        {tab === 'holidays' && (
          <>
            <TagHolidays tag={tag.name} given={given} others={holidays.filter((h) => !given.includes(h))}
              members={members.length} onChanged={changed} />
            <MessagesSection tag={tag.name} holidayChoices={given} allowImport
              noHolidays={`${tag.name} gives no holidays yet, so there's nothing to write for: give it one above.`} />
          </>
        )}

        {tab === 'report' && <TagStats tag={tag.name} />}
      </div>
    </main>
  )
}

/** The holidays a tag gives its members: give another, or take one back. */
function TagHolidays({ tag, given, others, members, onChanged }: {
  tag: string; given: Holiday[]; others: Holiday[]; members: number; onChanged: (m: string) => void
}) {
  const [pick, setPick] = useState('')
  const act = useAction()

  async function give(e: FormEvent) {
    e.preventDefault()
    const h = others.find((x) => String(x.id) === pick)
    if (!h) return
    const r = await act.run(() => post<{ added: number; removed: number; retired: number }>(
      `/holidays/${h.id}/tags`, { tags: [tag] }))
    if (r) { setPick(''); onChanged(`${tag} gives ${h.name} now. ${describeChanges(r)}`) }
  }

  async function takeBack(h: Holiday) {
    if (!window.confirm(`Stop giving ${h.name} to ${tag}?\n\nIts ${members} member(s) lose it, unless they have it another way. `
      + `Messages written for ${tag} on ${h.name} are kept, but not used.`)) return
    const r = await act.run(() => del<{ added: number; removed: number; retired: number }>(
      `/holidays/${h.id}/tags/${enc(tag)}`))
    if (r) onChanged(`${tag} doesn't give ${h.name} any more. ${describeChanges(r)}`)
  }

  return (
    <section className="card stack" aria-label="Holidays it gives">
      <h2>Holidays it gives ({given.length})</h2>
      {given.length === 0 ? <p className="muted">None yet: give one below, and everyone in {tag} gets it.</p> : (
        <ul className="plain chips">
          {given.map((h) => (
            <li key={h.id} className="chip">
              <Link to={`/holidays/${h.id}`}>{h.name}</Link>
              {h.next && <span className="muted small"> {fmtDay(h.next)}</span>}
              <button className="link" disabled={act.busy} aria-label={`Stop giving ${h.name}`}
                onClick={() => takeBack(h)}>×</button>
            </li>
          ))}
        </ul>
      )}
      {others.length > 0 && (
        <form className="filters" onSubmit={give}>
          <div className="field">
            <label htmlFor="tag-give">Give a holiday</label>
            <select id="tag-give" value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="">Choose…</option>
              {others.map((h) => <option key={h.id} value={h.id}>{h.name}{h.next ? ` (${whenText(daysFromToday(h.next))})` : ''}</option>)}
            </select>
          </div>
          <button className="primary" disabled={act.busy || !pick}>Give</button>
        </form>
      )}
      <p className="muted small">Everyone in {tag} gets the holidays it gives: drafts on the day, with its messages
        below (or the default). Exclude one person from a holiday on the holiday's page.</p>
      {act.error && <p className="error">{act.error}</p>}
    </section>
  )
}

/** What you call everyone in it ("bro"), for {term}: only people with none yet, unless replace;
 * or, with people ticked in Members, just them (always). */
function TagTerms({ tag, ticked, onSaved }: { tag: string; ticked: number[]; onSaved: (m: string) => void }) {
  const [words, setWords] = useState('')
  // People who already have their own words: keep them, add these after them, or replace them.
  // Ticked people always change, so for them it's add or replace.
  const [how, setHow] = useState<'keep' | 'add' | 'replace'>('keep')
  const act = useAction()
  const mode = ticked.length && how === 'keep' ? 'replace' : how

  async function save(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => post<{ set: number; kept: number; too_many: string[]; terms: string | null }>(
      `/tags/${enc(tag)}/terms`, { terms: words, add: mode === 'add', replace: mode === 'replace',
        ...(ticked.length ? { contact_ids: ticked } : {}) }))
    if (r) {
      setWords('')
      onSaved(`${r.set} now ${mode === 'add' ? 'also ' : ''}called ${r.terms ?? 'nothing'}`
        + (r.kept ? `; ${r.kept} kept their own (choose Add to theirs or Replace theirs to change them)` : '')
        + (r.too_many.length ? `; over 5 words with these, so left as they are: ${r.too_many.join(', ')}` : '') + '.')
    }
  }

  return (
    <section className="card stack" aria-label="What you call them">
      <h2>What you call them</h2>
      <form className="filters" onSubmit={save}>
        <div className="field">
          <label htmlFor="tag-terms">{ticked.length
            ? `Call the ${ticked.length} ticked ${ticked.length === 1 ? 'person' : 'people'}` : `Call everyone in ${tag}`}</label>
          <input id="tag-terms" value={words} placeholder="bro · or several: sis, queen"
            onChange={(e) => setWords(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="tag-terms-how">If they have their own</label>
          <select id="tag-terms-how" value={mode} onChange={(e) => setHow(e.target.value as typeof how)}>
            {ticked.length === 0 && <option value="keep">Keep theirs</option>}
            <option value="add">Add to theirs</option>
            <option value="replace">Replace theirs</option>
          </select>
        </div>
        <button className="primary" disabled={act.busy || !words.trim()}>Set</button>
      </form>
      <p className="muted small">For {'{term}'} in messages (“Merry Christmas, {'{term}'}!”): each person gets one of
        these words. <strong>Add to theirs</strong> keeps their words and adds these after them, no repeats (“bro, king”
        + “fam” = “bro, king, fam”); anyone it would take past 5 is left as they are. To call only some of them this,
        tick them in Members above. Change one person’s on their page.</p>
      {act.error && <p className="error">{act.error}</p>}
    </section>
  )
}

/** One time zone for everyone in it: only people with none yet, unless replace; or, with
 *  people ticked in Members, just them (always). */
function TagZone({ tag, ticked, onSaved }: { tag: string; ticked: number[]; onSaved: (m: string) => void }) {
  const [zone, setZone] = useState('')
  const [replace, setReplace] = useState(false)
  const act = useAction()
  const n = ticked.length

  async function save(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => post<{ set: number; kept: number; zone: string | null }>(
      `/tags/${enc(tag)}/time-zone`, n ? { zone, contact_ids: ticked } : { zone, replace }))
    if (r) {
      setZone('')
      onSaved(`${r.set} now on ${r.zone ?? 'no time zone'}`
        + (r.kept ? `; ${r.kept} kept their own (tick “Also change…” to change them)` : '') + '.')
    }
  }

  return (
    <section className="card stack" aria-label="Time zone">
      <h2>Time zone</h2>
      <form className="filters" onSubmit={save}>
        <ZonePicker id="tag-zone" value={zone} onChange={setZone}
          label={n ? `For the ${n} ticked ${n === 1 ? 'person' : 'people'}` : `For everyone in ${tag}`} />
        {n === 0 && (
          <label className="check small">
            <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
            Also change people who have their own
          </label>
        )}
        <button className="primary" disabled={act.busy || !zone.trim()}>Set</button>
      </form>
      <p className="muted small">Their messages go at your daily run time in their time zone. Tick people in Members
        above to set it for just them. Change one person’s on their page.</p>
      {act.error && <p className="error">{act.error}</p>}
    </section>
  )
}

/** Reach out to everyone with this tag at least this often. */
function TagInterval({ tag, onSaved }: { tag: TagRow; onSaved: (m: string) => void }) {
  const preset = tag.every_days === null ? '' : INTERVALS.some(([d]) => d === tag.every_days)
    ? String(tag.every_days) : 'custom'
  const [choice, setChoice] = useState(preset)
  const [custom, setCustom] = useState(tag.every_days && preset === 'custom' ? String(tag.every_days) : '')
  const act = useAction()

  async function save(e: FormEvent) {
    e.preventDefault()
    const every = choice === '' ? null : choice === 'custom' ? Number(custom) : Number(choice)
    const r = await act.run(() => patch(`/tags/${enc(tag.name)}`, { every_days: every }))
    if (r) onSaved(every ? 'Saved: members show up in Reach out once it\u2019s been longer than that.' : 'Interval off.')
  }

  return (
    <section className="card stack">
      <h2>Keep in touch</h2>
      <form className="filters" onSubmit={save}>
        <div className="field">
          <label htmlFor="tag-every">Reach out to everyone here</label>
          <select id="tag-every" value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value="">No interval</option>
            {INTERVALS.map(([d, label]) => <option key={d} value={String(d)}>{label}</option>)}
            <option value="custom">Every … days</option>
          </select>
        </div>
        {choice === 'custom' && (
          <div className="field">
            <label htmlFor="tag-days">Days</label>
            <input id="tag-days" type="number" min={1} max={3650} required value={custom}
              onChange={(e) => setCustom(e.target.value)} />
          </div>
        )}
        <button className="primary" disabled={act.busy}>Save</button>
      </form>
      <p className="muted small">With several tags the most frequent wins; a person’s own setting beats both.</p>
      <label className="check">
        <input type="checkbox" disabled={act.busy} checked={Boolean(tag.protected)} onChange={async (e) => {
          const on = e.target.checked
          if (await act.run(() => patch(`/tags/${enc(tag.name)}`, { protected: on }))) {
            onSaved(on ? 'Protected: the tidy-up waits longer before suggesting to archive them.' : 'Not protected.')
          }
        }} />
        Protected: the monthly tidy-up waits longer before suggesting to archive anyone here
      </label>
      <label className="check">
        <input type="checkbox" disabled={act.busy} checked={Boolean(tag.reach_out)} onChange={async (e) => {
          const on = e.target.checked
          if (await act.run(() => patch(`/tags/${enc(tag.name)}`, { reach_out: on }))) {
            onSaved(on ? 'Reach-out reminders on for this tag.'
              : 'Reach-out reminders off for this tag (people with their own interval still get theirs).')
          }
        }} />
        Reach-out reminders (“it’s been a while”) for people here
      </label>
      {act.error && <p className="error">{act.error}</p>}
    </section>
  )
}
