import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { ApiError, del, get, patch, post } from '../api.ts'
import ActivityChart from '../components/ActivityChart.tsx'
import Composer from '../components/Composer.tsx'
import ConnectionsSection from '../components/ConnectionsSection.tsx'
import ContactPhoto from '../components/ContactPhoto.tsx'
import DraftCard from '../components/DraftCard.tsx'
import FamilySection from '../components/FamilySection.tsx'
import GiftsSection from '../components/GiftsSection.tsx'
import KeepInTouch from '../components/KeepInTouch.tsx'
import MessagesSection from '../components/MessagesSection.tsx'
import NotesSection from '../components/NotesSection.tsx'
import Occasions from '../components/Occasions.tsx'
import PatternsSection from '../components/PatternsSection.tsx'
import RemindersSection from '../components/RemindersSection.tsx'
import TimelineSection from '../components/TimelineSection.tsx'
import HowMetCard from '../components/HowMetCard.tsx'
import TagPicker from '../components/TagPicker.tsx'
import { useTagNames } from '../tagNames.ts'
import { enc, NUMBER_NAMES, splitTags } from '../format.ts'
import type { ActivityMonth, ContactDetail, OutboxItem, Rhythm, TimezoneChoices } from '../types.ts'
import { useAction } from '../useAction.ts'
import { fmtUtcDay } from '../prefs.ts'
import { utcOffset, zoneOption, zoneText } from '../sendTimes.ts'
import CitySearch from '../components/CitySearch.tsx'
import { serviceText } from '../channels.ts'
import { useSendStatus } from '../status.ts'

const UNSENT = ['draft', 'approved', 'failed', 'unknown']

/** Every time zone the browser knows, for the time zone box. */
const TIME_ZONES: string[] = (() => {
  try { return Intl.supportedValuesOf('timeZone') } catch { return [] }
})()

/** The contact page's tabs, kept in the address (?tab=activity) so back and links work.
 *  Who they are stays in the panel beside them, whichever tab is open. */
const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'activity', label: 'Activity' },
  { key: 'timeline', label: 'Timeline' },
  { key: 'occasions', label: 'Messages & dates' },
  { key: 'people', label: 'People & gifts' },
] as const
/** Tabs that were merged into others (old links still land in the right place). */
const OLD_TABS: Record<string, string> = { notes: 'overview', history: 'timeline',
  family: 'people', connections: 'people' }
type TabKey = typeof TABS[number]['key']

function day(ts: string | null): string {
  return fmtUtcDay(ts)
}

export default function Contact() {
  const id = Number(useParams().id)
  const navigate = useNavigate()
  const [contact, setContact] = useState<ContactDetail | null>(null)
  const [outbox, setOutbox] = useState<OutboxItem[]>([])
  const [act, setAct] = useState<{ months: ActivityMonth[]; last_synced: string | null; rhythm: Rhythm } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const removing = useAction()
  const switching = useAction()
  const [params, setParams] = useSearchParams()
  const askable = Boolean(useSendStatus().ask)      // Ask Carmen is set up: offer "Ask about …"
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([])
  const askedRaw = params.get('tab') ?? ''
  const asked = OLD_TABS[askedRaw] ?? askedRaw
  // An old link to Notes opens Overview at that part.
  const { hash } = useLocation()                     // #compose: "Write a message" from Ask
  const oldPart = askedRaw === 'notes' ? 'notes' : hash === '#compose' ? 'compose' : null
  const tab: TabKey = TABS.find((t) => t.key === asked)?.key ?? 'overview'

  function openTab(key: TabKey) {
    setParams(key === 'overview' ? {} : { tab: key }, { replace: true })
  }

  function tabKeys(e: KeyboardEvent, i: number) {  // arrow keys move between tabs
    const next = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1
      : e.key === 'Home' ? 0 : e.key === 'End' ? TABS.length - 1 : null
    if (next === null) return
    e.preventDefault()
    const j = (next + TABS.length) % TABS.length
    openTab(TABS[j].key)
    tabRefs.current[j]?.focus()
  }

  /** Open Overview and scroll to one of its parts (the panel's Message / Note / Remind). */
  function jump(part: string) {
    openTab('overview')
    window.setTimeout(() => document.getElementById(part)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60)
  }

  const load = useCallback(async () => {
    try {
      const [c, all, a] = await Promise.all([
        get<ContactDetail>(`/contacts/${id}`), get<OutboxItem[]>('/outbox'),
        get<{ months: ActivityMonth[]; last_synced: string | null; rhythm: Rhythm }>(`/contacts/${id}/activity?months=12`)])
      setContact(c)
      setAct(a)
      setOutbox(all.filter((x) => x.contact_id === id))
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load this contact')
    }
  }, [id])

  // Fetching on open; state is only set once the requests finish.
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const loaded = contact !== null
  useEffect(() => {
    if (!loaded || !oldPart) return
    const t = window.setTimeout(() => document.getElementById(oldPart)?.scrollIntoView({ block: 'start' }), 300)
    return () => window.clearTimeout(t)
  }, [loaded, oldPart])

  const changed = (message?: string) => { setFlash(message ?? null); void load() }

  async function setMe(on: boolean) {
    if (on && !window.confirm(`Mark ${contact?.name} as you? You get no drafts, reach-out reminders or tidy-up `
      + 'suggestions, and aren’t counted in the Report. You can still write to yourself.')) return
    const r = await removing.run(() => post(`/contacts/${id}/me`, { me: on }))
    if (r) changed(on ? 'This is you now.' : 'Not you any more: treated like anyone else.')
  }

  async function setArchived(on: boolean) {
    if (on && !window.confirm(`Archive ${contact?.name}? No drafts or reach-out reminders for them, and they `
      + 'leave lists and reports; their unsent messages are skipped. Everything is kept, and Unarchive brings them back.')) return
    const r = await removing.run(() => post<{ skipped?: number }>(`/contacts/${id}/${on ? 'archive' : 'unarchive'}`))
    if (r) changed(on ? `Archived${r.skipped ? ` (${r.skipped} unsent message(s) skipped)` : ''}.` : 'Back: drafts and reminders again.')
  }

  async function remove() {
    if (!contact) return
    if (!window.confirm(`Remove ${contact.name}?\n\nThis deletes their occasions and messages, ` +
      'including sent history. It can’t be undone.')) return
    const r = await removing.run(() => del(`/contacts/${id}?confirm=true`))
    if (r) navigate('/contacts')
  }

  if (error && !contact) {
    return <main className="page"><p className="error">{error}</p><Link to="/contacts">All contacts</Link></main>
  }
  if (!contact) return <main className="page"><p className="muted">Loading…</p></main>

  const unsent = outbox.filter((x) => UNSENT.includes(x.status))
  const counts: Partial<Record<TabKey, number>> = { overview: unsent.length }
  const service = serviceText(contact)
  const named = new Map((contact.handles ?? []).map((h) => [h.handle, h.label]))
  const labelOf = (h: string) => named.get(h) ?? null
  const wa = contact.whatsapp_suggestion

  const first = contact.nickname ?? contact.name.split(' ')[0]
  const rhythm = act?.last_synced && act.rhythm.text ? act.rhythm : null

  return (
    <main className="page wide">
      <nav className="small crumbs" aria-label="Breadcrumb"><Link to="/contacts">Contacts</Link> / {contact.name}</nav>
      {removing.error && <p className="error">{removing.error}</p>}
      {flash && <p className="ok" role="status">{flash}</p>}

      <div className="profile-layout">
        <aside className="profile stack" aria-label={`About ${contact.name}`}>
          <section className="card stack profile-card">
            <ContactPhoto id={contact.id} name={contact.name} kind={contact.kind} photoId={contact.photo_id}
              source={contact.photo_source} onChange={changed}>
              <div className="profile-name">
                <h1>{contact.name}{contact.is_me && <span className="badge you">you</span>}</h1>
                <span className="id-chip" title="Its id, for crm commands">#{contact.id}</span>
                {contact.notes && <p className="about">{contact.notes}</p>}
              </div>
            </ContactPhoto>
            {contact.tags.length > 0 && (
              <div className="profile-tags">
                {contact.tags.map((t) => <Link key={t} className="badge" to={`/tags/${enc(t)}`}>{t}</Link>)}
              </div>
            )}
            <div className="profile-actions">
              <button className="primary" onClick={() => jump('compose')}>Message</button>
              <button onClick={() => jump('notes')}>Note</button>
              <button onClick={() => jump('reminders')}>Remind</button>
              {askable && contact.kind === 'person' && !contact.is_me
                && <Link className="button-link" to={`/ask?about=${contact.id}`}>Ask about {first}</Link>}
            </div>
          </section>

          {rhythm && (
            <section className={`card stack small${rhythm.slipping ? ' slipping' : ''}`}>
              <h2 className="card-title">Rhythm</h2>
              <p>{rhythm.text.charAt(0).toUpperCase() + rhythm.text.slice(1)}.
                {rhythm.slipping && <> <span className="warn-text">That’s well past your usual.</span></>}</p>
            </section>
          )}

          <section className="card facts small">
            {contact.nickname && <div><span className="muted">Called</span> “{contact.nickname}”</div>}
            {contact.terms && <div><span className="muted">You call them</span> {contact.terms}</div>}
            <div><span className="muted">{contact.kind === 'group' ? 'Group chat' : 'Sends to'}</span>{' '}
              {contact.kind === 'group' ? null : numberText(contact.handle, labelOf)}
              {service && <span className="muted"> · {service}</span>}</div>
            {wa && (
              <div className="stack" role="note">
                <span>Most of your messages with {first} this year were on WhatsApp ({wa.whatsapp} of{' '}
                  {wa.whatsapp + wa.messages}).</span>
                <span className="actions">
                  <button disabled={switching.busy} onClick={async () => {
                    if (await switching.run(() => post('/whatsapp/suggestions/switch', { ids: [contact.id] }))) {
                      changed(`${contact.name} is now on WhatsApp: approved messages wait for you to tap and send.`)
                    }
                  }}>Send on WhatsApp</button>
                  <button disabled={switching.busy} onClick={async () => {
                    if (await switching.run(() => post('/whatsapp/suggestions/keep', { ids: [contact.id] }))) {
                      changed(`Kept ${contact.name} on Messages.`)
                    }
                  }}>Keep on Messages</button>
                </span>
                {switching.error && <span className="error">{switching.error}</span>}
              </div>
            )}
            {contact.kind === 'person' && contact.other_handles.length > 0 && (
              <div>
                <label htmlFor="send-to" className="inline-label">Messages go to </label>
                <select id="send-to" value={contact.handle} disabled={removing.busy} onChange={async (e) => {
                  const handle = e.target.value
                  if (await removing.run(() => post(`/contacts/${contact.id}/send-to`, { handle }))) {
                    changed(`Messages to ${contact.name} now go to ${handle}.`)
                  }
                }}>
                  {[contact.handle, ...contact.other_handles].map((h) => <option key={h} value={h}>{numberText(h, labelOf)}</option>)}
                </select>
                <span className="muted block">The others still count as being in touch.</span>
              </div>
            )}
            {contact.timezone && <div><span className="muted">Time zone</span> {zoneText(contact.timezone)}</div>}
            <div><span className="muted">Last sent</span> {day(contact.last_sent_at)}
              <span className="muted"> · heard from</span> {day(contact.last_received_at)}</div>
            {(contact.whatsapp_last_sent_at || contact.whatsapp_last_received_at) && (
              <div><span className="muted">WhatsApp: sent</span> {day(contact.whatsapp_last_sent_at)}
                <span className="muted"> · heard from</span> {day(contact.whatsapp_last_received_at)}</div>
            )}
            {contact.calls?.last_call_at && (
              <div><span className="muted">Last call</span> {day(contact.calls.last_call_at)}
                <span className="muted"> · last {contact.calls.months} months:</span> {contact.calls.outgoing} made,{' '}
                {contact.calls.incoming} taken{contact.calls.missed ? `, ${contact.calls.missed} missed` : ''},
                {' '}{contact.calls.minutes} min</div>
            )}
            {contact.wants_personal ? <div>Wants a personal message for holidays</div> : null}
            {contact.latest_note && (
              <div><span className="muted">Latest note ({contact.latest_note.day})</span> {contact.latest_note.body}</div>
            )}
          </section>

          <KeepInTouch contact={contact} onChanged={changed} />

          <div className="actions small profile-more">
            <button onClick={() => { setEditing((v) => !v); openTab('overview') }}>{editing ? 'Cancel editing' : 'Edit'}</button>
            {contact.kind === 'person' && (
              <Link className="button-link" to={`/contacts/duplicates?keep=${contact.id}`}>Merge with…</Link>)}
            {contact.kind === 'person' && (
              <button disabled={removing.busy} onClick={() => setMe(!contact.is_me)}
                title={contact.is_me ? 'Treat them like anyone else' : 'This contact is you'}>
                {contact.is_me ? 'Not me' : 'This is me'}</button>
            )}
            {contact.kind === 'person' && !contact.is_me && (
              <button disabled={removing.busy} onClick={() => setArchived(!contact.archived_at)}>
                {contact.archived_at ? 'Unarchive' : 'Archive'}</button>
            )}
            <button className="danger-quiet" disabled={removing.busy} onClick={remove}>Remove</button>
          </div>
        </aside>

        <div className="profile-main">
          {contact.archived_at && (
            <p className="note">Archived on {fmtUtcDay(contact.archived_at)}: no drafts or reach-out reminders, and not in
              lists or reports. Everything is kept.</p>
          )}
          {contact.is_me && (
            <p className="muted small">This is you: no drafts, reach-out reminders or tidy-up suggestions, and you aren’t
              in the Report. Write to yourself any time (test sends).</p>
          )}

          <div className="tabs" role="tablist" aria-label={`About ${contact.name}`}>
            {TABS.map((t, i) => (
              <button key={t.key} id={`tab-${t.key}`} role="tab" aria-selected={t.key === tab}
                aria-controls={`panel-${t.key}`} tabIndex={t.key === tab ? 0 : -1}
                ref={(el) => { tabRefs.current[i] = el }}
                className={t.key === tab ? 'tab active' : 'tab'} onClick={() => openTab(t.key)}
                onKeyDown={(e) => tabKeys(e, i)}>
                {t.key === 'activity' && contact.kind === 'group' ? 'Activity & members'
                  : t.key === 'people' && contact.kind === 'group' ? 'Connections' : t.label}
                {counts[t.key] ? <span className="count">{counts[t.key]}</span> : null}
              </button>
            ))}
          </div>

          <div className="stack" role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
            {tab === 'overview' && (
              <>
                {editing && <EditContact contact={contact} onSaved={() => { setEditing(false); changed('Saved.') }} />}

                {!contact.timezone && contact.timezone_choices?.suggested && !editing && contact.send_via !== 'whatsapp' && (
                  <TimezoneHint contactId={id} suggested={contact.timezone_choices.suggested} onChanged={changed} />
                )}

                {unsent.length > 0 && (
                  <section className="stack">
                    <h2>Waiting to send</h2>
                    {unsent.map((x) => <DraftCard key={`${x.id}-${x.status}-${x.body}`} item={x}
                      showName={false} onChanged={changed} />)}
                  </section>
                )}

                <div id="compose" className="anchor">
                  <Composer contactId={id} name={contact.name} whatsapp={contact.send_via === 'whatsapp'}
                    callName={first} onDone={changed} />
                </div>
                <div className="overview-pair">
                  <div id="notes" className="anchor"><NotesSection contactId={id} onChanged={() => changed()} /></div>
                  <div id="reminders" className="anchor"><RemindersSection contactId={id} /></div>
                </div>
                {contact.kind === 'person' && !contact.is_me && (
                  <div id="how-met" className="anchor"><HowMetCard contact={contact} onChanged={changed} /></div>
                )}
              </>
            )}

            {tab === 'timeline' && <TimelineSection contactId={id} />}

            {tab === 'activity' && (
              <>
                <section className="card stack">
                  <h2>Activity, last 12 months</h2>
                  {!act ? <p className="muted">Loading…</p>
                    : !act.last_synced ? (
                      <p className="muted">No Messages history yet: run <code>crm sync-stats</code> in Terminal.</p>
                    ) : act.months.every((m) => !m.sent && !m.received) ? (
                      <p className="muted">No messages with {contact.name} in the last 12 months
                        {contact.kind === 'person' ? ' (one-to-one; group chats count for the group)' : ''}.</p>
                    ) : (
                      <>
                        <p className={act.rhythm.slipping ? 'note' : 'muted'}>
                          {act.rhythm.text.charAt(0).toUpperCase() + act.rhythm.text.slice(1)}.
                          {act.rhythm.slipping && ' That\u2019s well past your usual: maybe reach out?'}
                        </p>
                        <ActivityChart months={act.months} name={contact.name} />
                        <p className="small"><Link to={`/report?compare=${contact.id}`}>
                          Compare {contact.kind === 'group' ? 'this chat' : contact.name.split(' ')[0]} with others</Link></p>
                      </>
                    )}
                </section>
                <PatternsSection contactId={id} firstName={first} />
              </>
            )}

            {tab === 'occasions' && (
              <>
                <Occasions contactId={id} occasions={contact.occasions} onChanged={changed}
                  group={contact.kind === 'group'} />
                <MessagesSection contactId={id} />
              </>
            )}

            {tab === 'people' && (
              <>
                {contact.kind === 'person' && (
                  <>
                    <FamilySection contactId={id} name={first} onChanged={(m) => changed(m)} />
                    <GiftsSection contactId={id} name={first} />
                  </>
                )}
                <ConnectionsSection contactId={id} name={contact.name} isMe={Boolean(contact.is_me)} />
              </>
            )}
          </div>
        </div>
      </div>
    </main>
  )
}

/** Their number is from another country but they have no time zone: offer its zones. */
function TimezoneHint({ contactId, suggested, onChanged }: {
  contactId: number; suggested: NonNullable<TimezoneChoices['suggested']>; onChanged: (m?: string) => void
}) {
  const act = useAction()
  async function use(zone: string, label: string) {
    if (await act.run(() => patch(`/contacts/${contactId}`, { timezone: zone }))) {
      onChanged(`Time zone set to ${label}: their messages now go out at your daily run time there.`)
    }
  }
  return (
    <section className="note small stack">
      <span>Their number is from {suggested.country} (+{suggested.code}), but no time zone is set, so their
        messages go out at your daily run time here. Use their time instead?</span>
      <span className="actions">
        {suggested.zones.slice(0, 4).map((z) => (
          <button key={z.zone} disabled={act.busy} title={zoneText(z.zone)} onClick={() => use(z.zone, z.label)}>
            {z.label} <span className="muted small">{utcOffset(z.zone)}</span></button>
        ))}
      </span>
      {act.error && <span className="error">{act.error}</span>}
    </section>
  )
}

function EditContact({ contact, onSaved }: { contact: ContactDetail; onSaved: () => void }) {
  const { run, busy, error } = useAction()
  const [name, setName] = useState(contact.name)
  const [nickname, setNickname] = useState(contact.nickname ?? '')
  const [firstName, setFirstName] = useState(contact.first_name ?? '')
  const [lastName, setLastName] = useState(contact.last_name ?? '')
  const [handle, setHandle] = useState(contact.handle)
  const [service, setService] = useState(contact.send_via === 'whatsapp' ? 'whatsapp' : contact.service ?? 'auto')
  const [timezone, setTimezone] = useState(contact.timezone ?? '')
  const tzChoices = contact.timezone_choices
  const listedZones = new Set([...(tzChoices?.suggested?.zones ?? []), ...(tzChoices?.common ?? [])].map((z) => z.zone))
  const [otherTz, setOtherTz] = useState(Boolean(contact.timezone) && !listedZones.has(contact.timezone ?? ''))
  const [tzCity, setTzCity] = useState<{ zone: string; label: string } | null>(null)
  const [tags, setTags] = useState<string[]>(contact.tags)
  const allTags = useTagNames()
  const [others, setOthers] = useState(contact.other_handles.join(', '))
  const savedLabels = new Map((contact.handles ?? []).map((h) => [h.handle, h.label ?? '']))
  const [labels, setLabels] = useState<Record<string, string>>(() => Object.fromEntries(savedLabels))
  const [wantsPersonal, setWantsPersonal] = useState(Boolean(contact.wants_personal))
  const [llmPrivate, setLlmPrivate] = useState(Boolean(contact.llm_private))
  const [terms, setTerms] = useState(contact.terms ?? '')
  const [notes, setNotes] = useState(contact.notes ?? '')

  async function submit(e: FormEvent) {
    e.preventDefault()
    const changes: Record<string, unknown> = {}
    if (name !== contact.name) changes.name = name
    if (nickname !== (contact.nickname ?? '')) changes.nickname = nickname
    if (firstName !== (contact.first_name ?? '')) changes.first_name = firstName
    if (lastName !== (contact.last_name ?? '')) changes.last_name = lastName
    if (handle !== contact.handle) changes.handle = handle
    if (contact.kind === 'person') {
      const wasWhatsApp = contact.send_via === 'whatsapp'
      if (service === 'whatsapp') {
        if (!wasWhatsApp) changes.send_via = 'whatsapp'
      } else {
        if (wasWhatsApp) changes.send_via = 'messages'
        if (service !== (contact.service ?? 'auto')) changes.service = service
      }
    }
    if (timezone !== (contact.timezone ?? '')) changes.timezone = timezone
    if (wantsPersonal !== Boolean(contact.wants_personal)) changes.wants_personal = wantsPersonal
    if (llmPrivate !== Boolean(contact.llm_private)) changes.llm_private = llmPrivate
    if (terms.trim() !== (contact.terms ?? '')) changes.terms = terms
    if (notes !== (contact.notes ?? '')) changes.notes = notes
    if (tags.join('\n') !== contact.tags.join('\n')) changes.tags = tags
    const newOthers = splitTags(others)
    if (newOthers.join('\n') !== contact.other_handles.join('\n')) changes.other_handles = newOthers
    if (contact.kind === 'person') {
      const named = Object.fromEntries([handle.trim(), ...newOthers]
        .filter((h) => h && (labels[h] ?? '').trim() !== (savedLabels.get(h) ?? ''))
        .map((h) => [h, (labels[h] ?? '').trim()]))
      if (Object.keys(named).length) changes.handle_labels = named
    }
    if (Object.keys(changes).length === 0) { onSaved(); return }
    if (await run(() => patch(`/contacts/${contact.id}`, changes))) onSaved()
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <div className="filters">
        <div className="field grow">
          <label htmlFor="ed-name">Name</label>
          <input id="ed-name" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ed-nick">Nickname (used for {'{first}'})</label>
          <input id="ed-nick" value={nickname} onChange={(e) => setNickname(e.target.value)} />
        </div>
      </div>
      <div className="field">
        <label htmlFor="ed-terms">What you call them (for {'{term}'})</label>
        <input id="ed-terms" value={terms} placeholder="bro · or several: sis, queen"
          onChange={(e) => setTerms(e.target.value)} />
        <span className="muted small">A message with {'{term}'} uses one of these (a different one on different
          days). Up to 5, comma-separated. Nobody without one gets a message that needs it.</span>
      </div>
      {contact.kind === 'person' && (
        <div className="filters">
          <div className="field">
            <label htmlFor="ed-first">First name</label>
            <input id="ed-first" value={firstName} placeholder={name.split(' ')[0] ?? ''}
              onChange={(e) => setFirstName(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="ed-last">Last name (used for {'{last}'})</label>
            <input id="ed-last" value={lastName}
              placeholder={name.trim().split(/\s+/).length > 1 ? name.trim().split(/\s+/).at(-1) : ''}
              onChange={(e) => setLastName(e.target.value)} />
          </div>
          <p className="muted small grow">Leave empty to use the first and last word of the name.</p>
        </div>
      )}
      <div className="filters">
        <div className="field grow">
          <label htmlFor="ed-handle">{contact.kind === 'group' ? 'Chat id' : 'Phone or email'}</label>
          <input id="ed-handle" required value={handle} onChange={(e) => setHandle(e.target.value)} />
        </div>
        {contact.kind === 'person' && (
          <div className="field">
            <label htmlFor="ed-service">Send with</label>
            <select id="ed-service" value={service} onChange={(e) => setService(e.target.value)}>
              <option value="auto">Auto (from Messages history)</option>
              <option value="imessage">iMessage</option>
              <option value="sms">SMS</option>
              <option value="whatsapp" disabled={!contact.whatsapp_ok}>
                WhatsApp (one tap{contact.whatsapp_ok ? '' : ': needs a phone number'})</option>
            </select>
            {service === 'whatsapp' && (
              <p className="muted small">Not sent automatically: on their day it waits in Drafts → WhatsApp with
                a button that opens WhatsApp with the message filled in. You press send.</p>
            )}
          </div>
        )}
        <div className="field zone-field">
          <label htmlFor="ed-tz">Time zone</label>
          <select id="ed-tz" value={otherTz ? '__other' : timezone} onChange={(e) => {
            if (e.target.value === '__other') { setOtherTz(true) } else { setOtherTz(false); setTimezone(e.target.value) }
          }}>
            <option value="">None: send at my daily run time</option>
            {tzCity && !listedZones.has(tzCity.zone) && <option value={tzCity.zone}>{zoneOption(tzCity.label, tzCity.zone)}</option>}
            {tzChoices?.suggested && (
              <optgroup label={`From their number (+${tzChoices.suggested.code}, ${tzChoices.suggested.country})`}>
                {tzChoices.suggested.zones.map((z) => <option key={z.zone} value={z.zone}>{zoneOption(z.label, z.zone)}</option>)}
              </optgroup>
            )}
            <optgroup label="Common">
              {(tzChoices?.common ?? []).map((z) => <option key={z.zone} value={z.zone}>{zoneOption(z.label, z.zone)}</option>)}
            </optgroup>
            <option value="__other">Other…</option>
          </select>
          {otherTz && (
            <>
              <input aria-label="Time zone name" value={timezone} onChange={(e) => setTimezone(e.target.value)}
                placeholder="Start typing a city, e.g. Europe/Lisbon" list="tz-names" />
              <datalist id="tz-names">{TIME_ZONES.map((z) => <option key={z} value={z} label={zoneText(z)} />)}</datalist>
            </>
          )}
          <CitySearch id="ed-tz-city" label="Time zone" onPick={(zone, label) => {
            setTzCity({ zone, label }); setOtherTz(false); setTimezone(zone)
          }} />
          <span className="muted small">Their messages go out at your daily run time there.</span>
        </div>
      </div>
      {contact.kind === 'person' && (
        <div className="field">
          <label htmlFor="ed-others">Other numbers / emails they use (comma-separated; their activity counts all of them)</label>
          <input id="ed-others" value={others} onChange={(e) => setOthers(e.target.value)}
            placeholder="sam@icloud.com, +1 206 555 0199" />
        </div>
      )}
      {contact.kind === 'person' && (
        <HandleNames handles={[handle.trim(), ...splitTags(others)].filter(Boolean)} labels={labels}
          onChange={(h, label) => setLabels({ ...labels, [h]: label })} />
      )}
      <TagPicker label="Tags" value={tags} onChange={setTags} options={allTags} />
      <div className="field">
        <label htmlFor="ed-notes">About (shown under the name)</label>
        <textarea id="ed-notes" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)}
          placeholder={contact.kind === 'group' ? 'e.g. the climbing crew' : 'e.g. college roommate, met through Jo'} />
      </div>
      <label className="check">
        <input type="checkbox" checked={wantsPersonal} onChange={(e) => setWantsPersonal(e.target.checked)} />
        Flag holiday drafts when there's no personal message for them
      </label>
      {contact.kind === 'person' && (
        <label className="check">
          <input type="checkbox" checked={llmPrivate} onChange={(e) => setLlmPrivate(e.target.checked)} />
          Keep their about line, reminders and catch-ups out of Improve suggestions
        </label>
      )}
      {error && <p className="error">{error}</p>}
      <div className="actions"><button className="primary" disabled={busy}>Save</button></div>
    </form>
  )
}


/** "Mobile: +12065550101", or just the number when it has no name. */
function numberText(handle: string, labelOf: (h: string) => string | null): string {
  const label = labelOf(handle)
  return label ? `${label}: ${handle}` : handle
}

/** What each of their numbers and emails is (Mobile, Home, Work, or your own words), one
 *  row per number in the form as it stands, so a new one can be named as it's added. */
function HandleNames({ handles, labels, onChange }: {
  handles: string[]; labels: Record<string, string>; onChange: (handle: string, label: string) => void
}) {
  const seen = new Set<string>()
  const rows = handles.filter((h) => !seen.has(h) && seen.add(h))
  return (
    <fieldset className="plain-fieldset stack handle-names">
      <legend className="small">What each one is (optional)</legend>
      {rows.map((h, i) => (
        <div key={h} className="handle-name">
          <label htmlFor={`hn-${i}`} className="handle-name-number">{h}
            {i === 0 && <span className="muted small block">messages go here</span>}</label>
          <input id={`hn-${i}`} list="number-names" value={labels[h] ?? ''} maxLength={30}
            placeholder={h.includes('@') ? 'Home, Work…' : 'Mobile, Home, Work…'}
            onChange={(e) => onChange(h, e.target.value)} />
        </div>
      ))}
      <datalist id="number-names">{NUMBER_NAMES.map((n) => <option key={n} value={n} />)}</datalist>
    </fieldset>
  )
}
