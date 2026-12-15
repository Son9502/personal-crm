// @vitest-environment jsdom
import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { ApiError } from './api.ts'
import { applyPrefs, DEFAULT_PREFS } from './prefs.ts'
import { useAction } from './useAction.ts'
import { usePaged } from './usePaged.ts'

afterEach(cleanup)
beforeEach(() => { localStorage.clear(); applyPrefs(DEFAULT_PREFS) })

describe('useAction', () => {
  test('busy while it runs, then the result', async () => {
    const { result } = renderHook(() => useAction())
    let finish!: (v: number) => void
    let out: Promise<number | undefined>
    act(() => { out = result.current.run(() => new Promise<number>((r) => { finish = r })) })
    expect(result.current.busy).toBe(true)
    await act(async () => { finish(7); expect(await out).toBe(7) })
    expect(result.current.busy).toBe(false)
    expect(result.current.error).toBeNull()
  })

  test("the server's message on failure, and the next try clears it", async () => {
    const { result } = renderHook(() => useAction())
    await act(async () => {
      expect(await result.current.run(() => Promise.reject(new ApiError(400, 'Already sent')))).toBeUndefined()
    })
    expect(result.current.error).toBe('Already sent')
    expect(result.current.busy).toBe(false)
    await act(async () => { await result.current.run(async () => 1) })
    expect(result.current.error).toBeNull()
  })

  test('anything else is "Something went wrong" (no stack traces on screen)', async () => {
    const { result } = renderHook(() => useAction())
    await act(async () => { await result.current.run(() => Promise.reject(new TypeError('x is undefined'))) })
    expect(result.current.error).toBe('Something went wrong')
  })
})

const items = Array.from({ length: 60 }, (_, i) => i + 1)

describe('usePaged', () => {
  test('25 a page to start (the Settings default), with "26–50 of 60"', () => {
    const { result } = renderHook(() => usePaged(items, 'test'))
    expect(result.current).toMatchObject({ size: 25, page: 1, pages: 3, total: 60, first: 1, last: 25 })
    act(() => result.current.setPage(2))
    expect(result.current).toMatchObject({ page: 2, first: 26, last: 50 })
    expect(result.current.rows[0]).toBe(26)
  })

  test('pages stay in range', () => {
    const { result } = renderHook(() => usePaged(items, 'test'))
    act(() => result.current.setPage(99))
    expect(result.current.page).toBe(3)
    expect(result.current).toMatchObject({ first: 51, last: 60 })
    act(() => result.current.setPage(-1))
    expect(result.current.page).toBe(1)
  })

  test('a new size goes back to page 1 and is remembered for this list only', () => {
    const { result } = renderHook(() => usePaged(items, 'test'))
    act(() => result.current.setPage(3))
    act(() => result.current.setSize(10))
    expect(result.current).toMatchObject({ size: 10, page: 1, pages: 6 })
    expect(localStorage.getItem('pageSize:test')).toBe('10')
    expect(renderHook(() => usePaged(items, 'test')).result.current.size).toBe(10)
    expect(renderHook(() => usePaged(items, 'other')).result.current.size).toBe(25)
  })

  test('All (0) shows everything on one page', () => {
    const { result } = renderHook(() => usePaged(items, 'test'))
    act(() => result.current.setSize(0))
    expect(result.current).toMatchObject({ pages: 1, first: 1, last: 60 })
    expect(result.current.rows).toHaveLength(60)
  })

  test('a new filter or sort (resetOn) goes back to page 1', () => {
    const { result, rerender } = renderHook(({ q }) => usePaged(items, 'test', q), { initialProps: { q: '' } })
    act(() => result.current.setPage(3))
    rerender({ q: '' })
    expect(result.current.page).toBe(3)
    rerender({ q: 'maya' })
    expect(result.current.page).toBe(1)
  })

  test('a shorter list pulls the page back; an empty one says 0–0', () => {
    const { result, rerender } = renderHook(({ list }) => usePaged(list, 'test'), { initialProps: { list: items } })
    act(() => result.current.setPage(3))
    rerender({ list: items.slice(0, 30) })
    expect(result.current).toMatchObject({ page: 2, pages: 2, first: 26, last: 30 })
    rerender({ list: [] })
    expect(result.current).toMatchObject({ page: 1, pages: 1, first: 0, last: 0, total: 0 })
  })

  test('the Settings default and a bad saved size', () => {
    applyPrefs({ ...DEFAULT_PREFS, page_size: '50' })
    expect(renderHook(() => usePaged(items, 'test')).result.current.size).toBe(50)
    localStorage.setItem('pageSize:test', '7')         // not one of the choices
    expect(renderHook(() => usePaged(items, 'test')).result.current.size).toBe(50)
  })

  test('storage switched off still works', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('off') })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('off') })
    const { result } = renderHook(() => usePaged(items, 'test'))
    act(() => result.current.setSize(10))
    expect(result.current.size).toBe(10)
    vi.restoreAllMocks()
  })
})
