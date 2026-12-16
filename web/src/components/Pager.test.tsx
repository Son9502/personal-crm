// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test } from 'vitest'
import { applyPrefs, DEFAULT_PREFS } from '../prefs.ts'
import { usePaged } from '../usePaged.ts'
import Pager from './Pager.tsx'

afterEach(cleanup)
beforeEach(() => { localStorage.clear(); applyPrefs(DEFAULT_PREFS) })

/** A list with its pager, as the pages use them. */
function List({ n }: { n: number }) {
  const paged = usePaged(Array.from({ length: n }, (_, i) => `Person ${i + 1}`), 'people')
  return <><Pager paged={paged} noun="people" /><ul>{paged.rows.map((r) => <li key={r}>{r}</li>)}</ul></>
}

test('hidden for 10 or fewer', () => {
  render(<List n={10} />)
  expect(screen.queryByRole('navigation')).toBeNull()
  expect(screen.getAllByRole('listitem')).toHaveLength(10)
})

test('Prev and Next move through the pages, and stop at the ends', async () => {
  const user = userEvent.setup()
  render(<List n={60} />)
  expect(screen.getByText('1–25 of 60 people')).toBeTruthy()
  const prev = screen.getByRole('button', { name: 'Previous page' }) as HTMLButtonElement
  const next = screen.getByRole('button', { name: 'Next page' }) as HTMLButtonElement
  expect(prev.disabled).toBe(true)
  await user.click(next)
  await user.click(next)
  expect(screen.getByText('51–60 of 60 people')).toBeTruthy()
  expect(screen.getByText('Page 3 of 3')).toBeTruthy()
  expect(next.disabled).toBe(true)
  expect(screen.getAllByRole('listitem')[0].textContent).toBe('Person 51')
})

test('Show All: one page, no Prev/Next, no "per page"', async () => {
  const user = userEvent.setup()
  render(<List n={60} />)
  await user.selectOptions(screen.getByLabelText('Show'), 'All')
  expect(screen.getAllByRole('listitem')).toHaveLength(60)
  expect(screen.queryByRole('button', { name: 'Next page' })).toBeNull()
  expect(screen.queryByText('per page')).toBeNull()
  expect(localStorage.getItem('pageSize:people')).toBe('0')
})

test('First and Last jump to the ends, and are off there', async () => {
  const user = userEvent.setup()
  render(<List n={140} />)                                     // 6 pages of 25
  const first = screen.getByRole('button', { name: 'First page' }) as HTMLButtonElement
  const last = screen.getByRole('button', { name: 'Last page' }) as HTMLButtonElement
  expect(first.disabled).toBe(true)
  await user.click(last)
  expect(screen.getByText('126–140 of 140 people')).toBeTruthy()
  expect(screen.getByText('Page 6 of 6')).toBeTruthy()
  expect(last.disabled).toBe(true)
  await user.click(screen.getByRole('button', { name: 'Previous page' }))
  await user.click(first)
  expect(screen.getByText('Page 1 of 6')).toBeTruthy()
  expect(screen.getAllByRole('listitem')[0].textContent).toBe('Person 1')
})

test('two pages: Prev and Next are enough, no First or Last', () => {
  render(<List n={40} />)
  expect(screen.getByRole('button', { name: 'Next page' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'First page' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Last page' })).toBeNull()
})
