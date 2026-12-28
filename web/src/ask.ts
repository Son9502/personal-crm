import { daysFromToday, friendlyDay } from './dates.ts'
import { sentence } from './format.ts'
import { fmtDay } from './prefs.ts'

/** One look-up: what it was, its label ("Read Maya Chen's page") and what came back. */
export interface Looked { tool: string; args: Record<string, unknown>; label: string; result: string }
export interface AskOccasion { label: string; kind: string; day: string; detail: string | null; gift_ideas: number }
/** Someone the answer names, with why they came up (dates and counts only). */
export interface AskPerson {
  id: number; name: string; first: string; kind: 'person' | 'group'; photo_id: number | null
  due: string | null; days_since: number | null; never_in_touch: boolean; last_in_touch: string | null
  occasion: AskOccasion | null; drafts: number
}
export type About = { kind: 'person'; id: number; name: string; first: string } | { kind: 'tag'; name: string }
/** Where to read more: a Help section or a page ("Help → Commands", "/help?section=commands"). */
export interface AskLink { label: string; to: string }
export interface AskReply {
  answer: string; looked_up: Looked[]; people: AskPerson[]; follow_ups: string[]; about: About | null; model: string
  /** From a question about Carmen itself; missing from a server older than these. */
  links?: AskLink[]; commands?: string[]
}
export interface Turn extends AskReply { question: string; seconds: number }
export interface AskStep { label: string; done: boolean }
export type AskEvent = ({ type: 'step' } & AskStep) | ({ type: 'answer' } & AskReply) | { type: 'error'; detail: string }

/** Shown until today's starters arrive, or if they can't be had. */
export const EXAMPLES = [
  'Who should I reach out to?',
  'What’s coming up this week?',
  'Who haven’t I talked to in two months?',
  'Who’s in my family tag?',
]

/** "Checked who's due · Read Maya Chen's page": what it looked up, in plain words. */
export function lookedUp(items: Pick<Looked, 'label'>[]): string {
  return items.map((x) => x.label).join(' · ')
}

/** The steps so far: every finished one, then what it's doing now (a new step replaces the
 *  one in progress: "Checking who's due" becomes "Checked who's due"). */
export function addStep(steps: AskStep[], step: AskStep): AskStep[] {
  return [...steps.filter((s) => s.done), step]
}

function when(day: string): string {
  const n = daysFromToday(day)
  if (n === 0) return 'today'
  if (n === 1) return 'tomorrow'
  if (n > 1 && n < 7) return new Date(`${day}T12:00`).toLocaleDateString(undefined, { weekday: 'short' })
  return fmtDay(day, false)
}

/** A person's row: a badge ("Due · 40 days", "Birthday Tue"), why they came up, and the
 *  one next step that's yours to take (it only opens a page: Ask itself changes nothing). */
export function personLine(p: AskPerson): {
  badge: string | null; tone: 'due' | 'date' | null; why: string; action: { label: string; to: string } | null
} {
  const o = p.occasion
  const badge = p.due ? (p.never_in_touch ? 'Due · never in touch' : `Due · ${p.days_since ?? 0} days`)
    : o ? `${o.label} ${when(o.day)}` : null
  const why: string[] = []
  if (p.due) why.push(sentence(p.due))
  if (o) {
    const extra = [o.detail, o.gift_ideas ? `${o.gift_ideas} gift idea${o.gift_ideas > 1 ? 's' : ''}` : null]
      .filter(Boolean).join(', ')
    why.push(`${o.label} ${friendlyDay(o.day)}${extra ? ` (${extra})` : ''}`)
  }
  if (!why.length) why.push(p.never_in_touch ? 'Never in touch' : `Last in touch ${fmtDay(p.last_in_touch)}`)
  const action = p.drafts > 0
    ? { label: p.drafts === 1 ? 'Review draft' : `Review ${p.drafts} drafts`, to: `/contacts/${p.id}` }
    : p.kind === 'person' ? { label: 'Write a message', to: `/contacts/${p.id}#compose` } : null
  return { badge, tone: p.due ? 'due' : o ? 'date' : null, why: why.join('. '), action }
}

/** The ?about= / ?tag= of /ask, as the server takes it. */
export function aboutQuery(about: About | null): string {
  if (!about) return ''
  return about.kind === 'person' ? `?contact_id=${about.id}` : `?tag=${encodeURIComponent(about.name)}`
}

/** "who's due?", "what should I get Maya": a question for Ask, not a name. */
export const looksLikeQuestion = (q: string) =>
  /\?\s*$/.test(q) || /^(who|what|when|where|which|how|why|whose|is|are|do|does|did|should|tell me)\b/i.test(q.trim())
