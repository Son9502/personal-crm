import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { post } from '../api.ts'
import { EXAMPLES, lookedUp, type AskReply, type Turn } from '../ask.ts'
import { useSendStatus } from '../status.ts'
import { useAction } from '../useAction.ts'

/** Ask Carmen: questions about your people, answered by the model on this Mac. */
export default function Ask() {
  const status = useSendStatus()
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const act = useAction()
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => { end.current?.scrollIntoView?.({ block: 'nearest' }) }, [turns, act.busy])

  async function ask(text: string) {
    const q = text.trim()
    if (!q || act.busy) return
    const r = await act.run(() => post<AskReply>('/ask', {
      question: q, history: turns.slice(-6).map((t) => ({ question: t.question, answer: t.answer })),
    }))
    if (r) { setTurns((prev) => [...prev, { ...r, question: q }]); setQuestion('') }
  }

  function submit(e: FormEvent) { e.preventDefault(); void ask(question) }

  const off = !status.ask
  return (
    <main className="page">
      <div className="page-head">
        <div>
          <h1>Ask</h1>
          <p className="muted">Questions about your people, in your own words. The model on this Mac looks things up
            in Carmen (who’s due, what’s coming up, someone’s page) and answers. Nothing leaves this Mac, it never sees
            what your messages say, and it can’t send or change anything.</p>
        </div>
        {turns.length > 0 && <div className="actions"><button onClick={() => setTurns([])}>Start over</button></div>}
      </div>

      {off && (
        <p className="muted" role="note">
          {status.demo ? 'The demo has no model: Ask works in your own Carmen once Ollama is set up.'
            : <>Ask needs Ollama on this Mac with a model that can look things up, like qwen3:8b: see <Link
              to="/help">Help → Ask</Link>.</>}
        </p>
      )}

      <section className="stack ask-thread" aria-label="Conversation">
        {turns.map((t, i) => (
          <article key={i} className="card ask-turn">
            <p className="ask-q"><strong>{t.question}</strong></p>
            <p className="ask-a">{t.answer}</p>
            {t.people.length > 0 && (
              <p className="small">{t.people.map((p, n) => (
                <span key={p.id}>{n > 0 && ' · '}<Link to={`/contacts/${p.id}`}>{p.name}</Link></span>
              ))}</p>
            )}
            <p className="muted small">
              {t.looked_up.length ? `Checked ${lookedUp(t.looked_up)}` : 'Checked nothing'} · {t.model}. It can be
              wrong: check their page.
            </p>
          </article>
        ))}
        {act.busy && <p className="muted" role="status">Thinking… (a few seconds on this Mac)</p>}
        <div ref={end} />
      </section>

      {act.error && <p className="error">{act.error}</p>}

      <form className="ask-form" onSubmit={submit}>
        <div className="field">
          <label htmlFor="ask-q">{turns.length ? 'Ask a follow-up' : 'Ask Carmen'}</label>
          <input id="ask-q" value={question} maxLength={500} disabled={off} autoComplete="off"
            placeholder={EXAMPLES[0]} onChange={(e) => setQuestion(e.target.value)} />
        </div>
        <button className="primary" disabled={off || act.busy || !question.trim()}>Ask</button>
      </form>
      {turns.length === 0 && !off && (
        <div className="chips" aria-label="Try asking">
          {EXAMPLES.map((ex) => (
            <button key={ex} type="button" className="chip" disabled={act.busy} onClick={() => void ask(ex)}>{ex}</button>
          ))}
        </div>
      )}
    </main>
  )
}
