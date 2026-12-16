// @vitest-environment jsdom
import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Pos } from './graphLayout.ts'
import { between, easeOut, reducedMotion, TWEEN_MS, useTweened } from './tween.ts'

const map = (o: Record<string, [number, number]>) => new Map<string, Pos>(Object.entries(o).map(([k, [x, y]]) => [k, { x, y }]))

// Animation frames turned by hand: frame(ms) runs what's waiting as if `ms` had passed since the start.
let waiting: FrameRequestCallback[] = []
let reduce = false
beforeEach(() => {
  waiting = []; reduce = false
  vi.spyOn(performance, 'now').mockReturnValue(0)
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => waiting.push(cb))
  vi.stubGlobal('cancelAnimationFrame', () => { waiting = [] })
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: reduce && q.includes('reduce') }))
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })
const frame = (ms: number) => act(() => { const now = waiting; waiting = []; now.forEach((cb) => cb(ms)) })

test('easeOut runs 0 to 1, fast then gentle, and stays in bounds', () => {
  expect(easeOut(0)).toBe(0)
  expect(easeOut(1)).toBe(1)
  expect(easeOut(0.5)).toBeCloseTo(0.875)
  expect(easeOut(-1)).toBe(0)
  expect(easeOut(2)).toBe(1)
})

test('between: part of the way for each, the new arrive in place, the gone are dropped', () => {
  const m = between(map({ a: [0, 0], b: [100, 50], gone: [1, 1] }), map({ a: [10, 20], b: [0, 0], new: [5, 5] }), 0.5)
  expect(Object.fromEntries(m)).toEqual({ a: { x: 5, y: 10 }, b: { x: 50, y: 25 }, new: { x: 5, y: 5 } })
})

test('reducedMotion reads the system setting', () => {
  expect(reducedMotion()).toBe(false)
  reduce = true
  expect(reducedMotion()).toBe(true)
})

test('useTweened: the first layout shows at once, a new one glides there and stops', () => {
  const empty = new Map<string, Pos>()
  const compact = map({ a: [0, 0] })
  const spread = map({ a: [100, 0] })
  const { result, rerender } = renderHook(({ t }) => useTweened(t), { initialProps: { t: empty } })
  rerender({ t: compact })
  expect(result.current).toBe(compact)                    // nothing was on screen: no glide
  expect(waiting).toHaveLength(0)
  rerender({ t: spread })
  expect(result.current.get('a')).toEqual({ x: 0, y: 0 })  // still where it was
  frame(TWEEN_MS / 2)
  expect(result.current.get('a')!.x).toBeCloseTo(87.5)     // eased: most of the way at half time
  frame(TWEEN_MS)
  expect(result.current).toBe(spread)
  expect(waiting).toHaveLength(0)                          // done, no more frames
})

test('useTweened: a change mid-glide carries on from where things are', () => {
  const { result, rerender } = renderHook(({ t }) => useTweened(t), { initialProps: { t: map({ a: [0, 0] }) } })
  rerender({ t: map({ a: [100, 0] }) })
  frame(TWEEN_MS / 2)                                      // a is at 87.5
  rerender({ t: map({ a: [0, 0] }) })
  expect(result.current.get('a')!.x).toBeCloseTo(87.5)     // no jump back to 100 or to 0
  frame(TWEEN_MS)
  expect(result.current.get('a')).toEqual({ x: 0, y: 0 })
})

test('useTweened: with reduced motion it jumps straight there', () => {
  reduce = true
  const spread = map({ a: [100, 0] })
  const { result, rerender } = renderHook(({ t }) => useTweened(t), { initialProps: { t: map({ a: [0, 0] }) } })
  rerender({ t: spread })
  expect(result.current).toBe(spread)
  expect(waiting).toHaveLength(0)
})
