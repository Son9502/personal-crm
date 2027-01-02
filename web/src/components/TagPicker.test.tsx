// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, expect, test } from 'vitest'
import TagPicker from './TagPicker.tsx'

afterEach(cleanup)

function Harness({ start = [] as string[], options = ['family', 'Book club', 'work'] }) {
  const [value, setValue] = useState<string[]>(start)
  return <>
    <TagPicker label="Tags" value={value} onChange={setValue} options={options} />
    <output data-testid="value">{value.join('|')}</output>
  </>
}
const value = () => screen.getByTestId('value').textContent

test('tap one of yours to add it; it leaves the suggestions and shows as a chip', async () => {
  const user = userEvent.setup()
  render(<Harness />)
  await user.click(screen.getByRole('button', { name: '+ family' }))
  expect(value()).toBe('family')
  expect(screen.queryByRole('button', { name: '+ family' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Remove family' }))
  expect(value()).toBe('')
  expect(screen.getByRole('button', { name: '+ family' })).toBeTruthy()
})

test('typing narrows them; Enter or a comma adds a new one, in the spelling you already use', async () => {
  const user = userEvent.setup()
  render(<Harness />)
  const box = screen.getByLabelText('Tags')
  await user.type(box, 'bo')
  expect(screen.getAllByRole('button', { name: /^\+ / }).map((b) => b.textContent)).toEqual(['+ Book club'])
  await user.clear(box)
  await user.type(box, 'BOOK  CLUB{Enter}')
  expect(value()).toBe('Book club')
  await user.type(box, 'college,')
  expect(value()).toBe('Book club|college')
  await user.type(box, 'college{Enter}')              // already there: not twice
  expect(value()).toBe('Book club|college')
  await user.type(box, '{Backspace}')                 // an empty box: Backspace takes the last off
  expect(value()).toBe('Book club')
})

test('a new one says so, and the Add button adds it', async () => {
  const user = userEvent.setup()
  render(<Harness options={[]} />)
  await user.type(screen.getByLabelText('Tags'), 'Tech Conf 2026')
  expect(screen.getByText(/makes “Tech Conf 2026” a new tag/)).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Add tag' }))
  expect(value()).toBe('Tech Conf 2026')
})

test('a long list shows the first ones, then Show all', async () => {
  const user = userEvent.setup()
  render(<Harness options={Array.from({ length: 30 }, (_, i) => `tag${i}`)} />)
  expect(screen.getAllByRole('button', { name: /^\+ / })).toHaveLength(24)
  await user.click(screen.getByRole('button', { name: 'Show all 30' }))
  expect(screen.getAllByRole('button', { name: /^\+ / })).toHaveLength(30)
})

test('leaving the box keeps a whole tag you typed, but not half of one (you may be picking it)', async () => {
  const user = userEvent.setup()
  render(<Harness />)
  await user.type(screen.getByLabelText('Tags'), 'work')
  await user.tab()
  expect(value()).toBe('work')
  await user.type(screen.getByLabelText('Tags'), 'fam')
  await user.click(screen.getByRole('button', { name: '+ family' }))
  expect(value()).toBe('work|family')
  await user.type(screen.getByLabelText('Tags'), 'brand new')
  await user.tab()
  expect(value()).toBe('work|family|brand new')
})
