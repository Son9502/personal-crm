import { expect, test } from 'vitest'
import { aboutQuery, addStep, lookedUp, looksLikeQuestion, personLine, type AskPerson } from './ask.ts'

const day = (n: number) => { const d = new Date(); d.setDate(d.getDate() + n); return d.toLocaleDateString('en-CA') }
const person = (extra: Partial<AskPerson> = {}): AskPerson => ({
  id: 3, name: 'Priya Raman', first: 'Priya', kind: 'person', photo_id: null, due: null, days_since: null,
  never_in_touch: false, last_in_touch: null, occasion: null, drafts: 0, ...extra,
})

test('what it looked up, in plain words', () => {
  expect(lookedUp([])).toBe('')
  expect(lookedUp([{ label: 'Checked who’s due' }, { label: 'Read Maya Chen’s page' }]))
    .toBe('Checked who’s due · Read Maya Chen’s page')
})

test('a new step replaces the one in progress; finished ones stay', () => {
  let s = addStep([], { label: 'Reading your question', done: false })
  s = addStep(s, { label: 'Read your question', done: true })
  s = addStep(s, { label: 'Checking who’s due', done: false })
  expect(s).toEqual([{ label: 'Read your question', done: true }, { label: 'Checking who’s due', done: false }])
  s = addStep(s, { label: 'Checked who’s due', done: true })
  expect(s.map((x) => x.label)).toEqual(['Read your question', 'Checked who’s due'])
})

test('a person’s row: why they came up, and the one next step', () => {
  const due = personLine(person({ due: 'every 30 days, 40 days since', days_since: 40, last_in_touch: day(-40) }))
  expect(due).toMatchObject({ badge: 'Due · 40 days', tone: 'due', action: { label: 'Write a message', to: '/contacts/3#compose' } })
  expect(due.why).toMatch(/^Every 30 days, 40 days since/)

  expect(personLine(person({ due: 'never in touch', never_in_touch: true })).badge).toBe('Due · never in touch')
  expect(personLine(person({ never_in_touch: true })).why).toBe('Never in touch')

  const bday = personLine(person({ occasion: { label: 'Birthday', kind: 'birthday', day: day(0), detail: 'turns 30', gift_ideas: 2 } }))
  expect(bday).toMatchObject({ badge: 'Birthday today', tone: 'date' })
  expect(bday.why).toMatch(/Birthday .*\(turns 30, 2 gift ideas\)/)
  expect(personLine(person({ occasion: { label: 'Birthday', kind: 'birthday', day: day(1), detail: null, gift_ideas: 0 } })).badge)
    .toBe('Birthday tomorrow')

  expect(personLine(person({ drafts: 1 })).action).toEqual({ label: 'Review draft', to: '/contacts/3' })
  expect(personLine(person({ drafts: 2 })).action?.label).toBe('Review 2 drafts')
  expect(personLine(person({ kind: 'group' })).action).toBeNull()          // nothing to write from here
})

test('the scope as the server takes it', () => {
  expect(aboutQuery(null)).toBe('')
  expect(aboutQuery({ kind: 'person', id: 4, name: 'Maya Chen', first: 'Maya' })).toBe('?contact_id=4')
  expect(aboutQuery({ kind: 'tag', name: 'old friends' })).toBe('?tag=old%20friends')
})

test('⌘K: a question, not a name', () => {
  for (const q of ['who is due?', 'What should I get Maya', 'tell me about Kofi', 'Maya?']) expect(looksLikeQuestion(q)).toBe(true)
  for (const q of ['Maya', 'Whoopi Goldberg', 'settings']) expect(looksLikeQuestion(q)).toBe(false)
})
