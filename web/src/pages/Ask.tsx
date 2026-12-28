import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, del, get, post, postStream } from '../api.ts'
import {
  aboutQuery, addStep, EXAMPLES, lookedUp, personLine, type About, type AskEvent, type AskPerson, type AskReply,
  type AskStep, type Turn,
} from '../ask.ts'
import Avatar from '../components/Avatar.tsx'
import PersonSelect from '../components/PersonSelect.tsx'
import { fmtDateTime } from '../prefs.ts'
import { useSendStatus } from '../status.ts'
import type { Contact } from '../types.ts'
import { useAction } from '../useAction.ts'

interface Saved { id: number; question: string; answer: string; model: string | null; note: string | null; created_at: string }
interface TagRow { name: string }

function PersonRow({ p }: { p: AskPerson }) {
  const { badge, tone, why, action } = personLine(p)
  return (
    <li className="ask-person">
      <Avatar id={p.id} name={p.name} photoId={p.photo_id} kind={p.kind} size={36} />
      <div className="ask-person-text">
        <div className="ask-person-name">
          <Link to={`/contacts/${p.id}`}>{p.name}</Link>
          {badge && <span className={`badge${tone === 'due' ? ' warn' : ''}`}>{badge}</span>}
        </div>
        <div className="muted small">{why}</div>
      </div>
      {action && <Link className="button-link" to={action.to}>{action.label}</Link>}
    </li>
  )
}

/** A command from the answer, to copy into Terminal. */
function Command({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <li className="ask-command">
      <code>{text}</code>
      <button type="button" className="small" aria-label={`Copy ${text}`} onClick={async () => {
        await navigator.clipboard?.writeText(text).catch(() => {})
        setCopied(true); window.setTimeout(() => setCopied(false), 2000)
      }}>{copied ? 'Copied' : 'Copy'}</button>
    </li>
  )
}

function Answer({ t, onAsk, busy, onSaved }: {
  t: Turn; onAsk: (q: string) => void; busy: boolean; onSaved: () => void
}) {
  const [seeing, setSeeing] = useState(false)
  const [copied, setCopied] = useState(false)
  const [wrong, setWrong] = useState<'closed' | 'open' | 'saved'>('closed')
  const [note, setNote] = useState('')
  const saving = useAction()
  const noteId = `wrong-${t.seconds}-${t.question.length}`

  async function copy() {
    await navigator.clipboard?.writeText(t.answer).catch(() => {})
    setCopied(true)
    window.setTimeout(() => setCopied(false), 2000)
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    if (await saving.run(() => post('/ask/feedback', {
      question: t.question, answer: t.answer, looked_up: t.looked_up, model: t.model, note: note.trim() || null,
    }))) { setWrong('saved'); onSaved() }
  }

  return (
    <article className="card ask-turn">
      <p className="ask-a">{t.answer}</p>
      {(t.commands ?? []).length > 0 && <ul className="ask-commands" aria-label="Commands">
        {t.commands!.map((c) => <Command key={c} text={c} />)}
      </ul>}
      {(t.links ?? []).length > 0 && <div className="chips" aria-label="Read more">
        {t.links!.map((l) => <Link key={l.to} className="chip chip-link" to={l.to}>{l.label} →</Link>)}
      </div>}
      {t.people.length > 0 && <ul className="ask-people" aria-label="People in the answer">
        {t.people.map((p) => <PersonRow key={p.id} p={p} />)}
      </ul>}
      {t.looked_up.length > 0 ? (
        <div className="stack-tight">
          <p className="small">
            <button type="button" className="link" aria-expanded={seeing} onClick={() => setSeeing(!seeing)}>
              {seeing ? 'Hide what it saw' : 'Show what it saw'}</button>
            <span className="muted"> · {lookedUp(t.looked_up)}</span>
          </p>
          {seeing && <div className="ask-saw">
            {t.looked_up.map((x, i) => (
              <div key={i}><strong className="small">{x.label}</strong><pre className="ask-result">{x.result}</pre></div>
            ))}
            <p className="muted small">That’s all it was given: never what your messages say.</p>
          </div>}
        </div>
      ) : <p className="muted small">It didn’t need to look anything up.</p>}
      {t.follow_ups.length > 0 && <div className="chips" aria-label="Ask next">
        {t.follow_ups.map((q) => <button key={q} type="button" className="chip chip-next" disabled={busy}
          onClick={() => onAsk(q)}>{q}</button>)}
      </div>}
      <div className="ask-tools">
        <span className="muted small">{t.seconds.toFixed(1)} s · {t.model} on this Mac · It can be wrong: check their page</span>
        <span className="actions">
          <button type="button" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
          {wrong === 'closed' && <button type="button" onClick={() => setWrong('open')}>Not right?</button>}
          {wrong === 'saved' && <span className="ok small" role="status">Saved on this Mac</span>}
        </span>
      </div>
      {wrong === 'open' && (
        <form className="ask-wrong" onSubmit={save}>
          <div className="field">
            <label htmlFor={noteId}>What was wrong? (optional)</label>
            <input id={noteId} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. Ben is due too" />
          </div>
          <button className="primary" disabled={saving.busy}>Save</button>
          <button type="button" onClick={() => setWrong('closed')}>Cancel</button>
          {saving.error && <span className="error">{saving.error}</span>}
        </form>
      )}
    </article>
  )
}

/** Ask Carmen: questions about your people, answered by the model on this Mac. */
export default function Ask() {
  const status = useSendStatus()
  const [params, setParams] = useSearchParams()
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const [steps, setSteps] = useState<AskStep[]>([])
  const [about, setAbout] = useState<About | null>(null)
  const [picking, setPicking] = useState(false)          // "Someone…" chosen: the person box shows
  const [starters, setStarters] = useState<string[]>(EXAMPLES)
  const [contacts, setContacts] = useState<Contact[]>([])
  const [tagRows, setTagRows] = useState<TagRow[]>([])
  const [saved, setSaved] = useState<Saved[]>([])
  const act = useAction()
  const end = useRef<HTMLDivElement>(null)
  const started = useRef(false)
  const off = !status.ask

  const loadSaved = useCallback(() => { get<Saved[]>('/ask/feedback').then(setSaved).catch(() => {}) }, [])

  async function ask(text: string, scope: About | null = about, before: Turn[] = turns) {
    const q = text.trim()
    if (!q || act.busy) return
    const t0 = performance.now()
    setSteps([{ label: 'Sending your question', done: false }])
    let reply: AskReply | null = null
    await act.run(() => postStream('/ask/stream', {
      question: q, history: before.slice(-6).map((t) => ({ question: t.question, answer: t.answer })),
      about: scope ? (scope.kind === 'person' ? { contact_id: scope.id } : { tag: scope.name }) : null,
    }, (raw) => {
      const e = raw as AskEvent
      if (e.type === 'step') setSteps((s) => addStep(s, { label: e.label, done: e.done }))
      else if (e.type === 'answer') reply = e
      else throw new ApiError(400, e.detail)
    }))
    setSteps([])
    const r = reply as AskReply | null
    if (r) {
      setTurns((prev) => [...prev, { ...r, question: q, seconds: (performance.now() - t0) / 1000 }])
      setQuestion('')
    }
  }

  // The focus from the link (?about=4 or ?tag=family), and a question to ask straight away (?q=, from ⌘K).
  useEffect(() => {
    if (off || started.current) return
    started.current = true
    const id = params.get('about'), tag = params.get('tag')
    const query = id ? `?contact_id=${id}` : tag ? `?tag=${encodeURIComponent(tag)}` : ''
    get<{ starters: string[]; about: About | null }>(`/ask/starters${query}`)
      .then((r) => { setStarters(r.starters); setAbout(r.about) }).catch(() => {})
    get<Contact[]>('/contacts').then((cs) => setContacts(cs.filter((c) => !c.archived_at))).catch(() => {})
    get<TagRow[]>('/tags').then(setTagRows).catch(() => {})
    loadSaved()
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [off])

  // ?q= (⌘K → Ask Carmen) is asked straight away, also when this page is already open.
  const asked = useRef<string | null>(null)
  const qParam = params.get('q')
  useEffect(() => {
    if (off || !qParam || asked.current === qParam) return
    asked.current = qParam
    setParams((p) => { p.delete('q'); return p }, { replace: true })
    void ask(qParam)
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [off, qParam])
  useEffect(() => { if (!qParam) asked.current = null }, [qParam])

  useEffect(() => { end.current?.scrollIntoView?.({ block: 'nearest' }) }, [turns, steps])

  function focus(next: About | null) {
    setAbout(next); setTurns([]); setPicking(false)
    setParams(next ? (next.kind === 'person' ? { about: String(next.id) } : { tag: next.name }) : {}, { replace: true })
    get<{ starters: string[] }>(`/ask/starters${aboutQuery(next)}`).then((r) => setStarters(r.starters))
      .catch(() => setStarters(EXAMPLES))
  }

  function chooseScope(value: string) {
    if (value === 'everyone') focus(null)
    else if (value === 'someone') setPicking(true)
    else focus({ kind: 'tag', name: value.slice(4) })
  }

  function submit(e: FormEvent) { e.preventDefault(); void ask(question) }

  const scopeValue = picking || about?.kind === 'person' ? 'someone' : about ? `tag:${about.name}` : 'everyone'
  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Ask</h1>
          <p className="muted">Questions about your people, the Report, or how to do something in Carmen, answered from
            what Carmen knows. It never sees what your messages say, and it can’t send or change anything.</p>
        </div>
        <div className="actions">
          {status.ask_model && <span className="badge ask-where" title="The model answering, on this Mac">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>
            On this Mac · {status.ask_model}</span>}
          {turns.length > 0 && <button onClick={() => setTurns([])}>Start over</button>}
        </div>
      </div>

      {off && (
        <p className="muted" role="note">
          {status.demo ? 'The demo has no model: Ask works in your own Carmen once Ollama is set up.'
            : <>Ask needs Ollama on this Mac with a model that can look things up, like qwen3:8b: see <Link
              to="/help?section=ask">Help → Ask</Link>.</>}
        </p>
      )}

      {!off && turns.length === 0 && !act.busy && (
        <section className="card stack-tight" aria-label="Try asking">
          <p className="small"><strong>{about ? `About ${about.name}` : 'For today'}</strong></p>
          <div className="chips">
            {starters.map((ex) => (
              <button key={ex} type="button" className="chip" onClick={() => void ask(ex)}>{ex}</button>
            ))}
          </div>
        </section>
      )}

      <section className="stack ask-thread" aria-label="Conversation">
        {turns.map((t, i) => (
          <div key={i} className="stack">
            <p className="ask-q">{t.question}</p>
            <Answer t={t} onAsk={(q) => void ask(q)} busy={act.busy} onSaved={loadSaved} />
          </div>
        ))}
        {act.busy && (
          <div className="card ask-working" role="status" aria-label="Working on it">
            <ul className="ask-steps">
              {steps.map((s, i) => <li key={i} className={s.done ? 'done' : 'now'}>{s.label}{s.done ? '' : '…'}</li>)}
            </ul>
            <p className="muted small">Usually 5 to 20 seconds on this Mac</p>
          </div>
        )}
        <div ref={end} />
      </section>

      {act.error && <p className="error">{act.error}</p>}

      <form className="card ask-form" onSubmit={submit}>
        <div className="field ask-scope">
          <label htmlFor="ask-about">About</label>
          <select id="ask-about" value={scopeValue} disabled={off} onChange={(e) => chooseScope(e.target.value)}>
            <option value="everyone">Everyone</option>
            <option value="someone">{about?.kind === 'person' ? about.name : 'Someone…'}</option>
            {tagRows.length > 0 && <optgroup label="A tag">
              {tagRows.map((t) => <option key={t.name} value={`tag:${t.name}`}>{t.name}</option>)}
            </optgroup>}
          </select>
        </div>
        {picking && (
          <div className="ask-scope">
            <PersonSelect label="Who" value={about?.kind === 'person' ? about.id : null}
              options={contacts.filter((c) => c.kind === 'person').map((c) => ({ id: c.id, name: c.name }))}
              onChange={(id) => {
                const c = contacts.find((x) => x.id === id)
                if (c) focus({ kind: 'person', id: c.id, name: c.name, first: c.nickname || c.name.split(' ')[0] })
              }} />
          </div>
        )}
        <div className="field grow">
          <label htmlFor="ask-q">{turns.length ? 'Ask a follow-up' : about ? `Ask about ${about.name}` : 'Ask Carmen'}</label>
          <input id="ask-q" value={question} maxLength={500} disabled={off} autoComplete="off"
            placeholder={starters[0] ?? EXAMPLES[0]} onChange={(e) => setQuestion(e.target.value)} />
        </div>
        <button className="primary" disabled={off || act.busy || !question.trim()}>Ask</button>
        <p className="muted small ask-hint">About your people, the Report, or how to do something in Carmen (and the
          command for it). Ask from any page: ⌘K, type a question, then choose Ask Carmen. Nothing you ask is saved.</p>
      </form>

      {saved.length > 0 && (
        <details className="card ask-saved">
          <summary>Answers you marked “Not right?” ({saved.length})</summary>
          <p className="muted small">Kept on this Mac only, to look back at. <code>crm ask --feedback</code> lists them too.</p>
          <ul className="stack">
            {saved.map((s) => (
              <li key={s.id} className="stack-tight">
                <strong>{s.question}</strong>
                <span className="ask-a small">{s.answer}</span>
                {s.note && <span className="small">What was wrong: {s.note}</span>}
                <span className="muted small">{fmtDateTime(s.created_at)} · {s.model}
                  {' '}<button type="button" className="link" onClick={async () => {
                    await del(`/ask/feedback/${s.id}`).catch(() => {}); loadSaved()
                  }}>Remove</button></span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </main>
  )
}
