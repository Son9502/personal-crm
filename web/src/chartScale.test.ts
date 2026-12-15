import { describe, expect, test } from 'vitest'
import { niceMax } from './chartScale.ts'

describe('niceMax (the top of a chart)', () => {
  test.each([
    [0, 4], [1, 4], [4, 4],                 // never under 4
    [5, 6], [7, 8], [9, 10], [10, 10],
    [11, 20], [21, 30], [31, 40], [41, 50], [55, 60], [61, 80], [99, 100],
    [101, 150], [160, 200], [251, 300], [1234, 1500],
  ])('%d -> %d', (v, top) => {
    expect(niceMax(v)).toBe(top)
  })

  test('nothing to show (NaN, negative) still gives a usable axis', () => {
    expect(niceMax(Number.NaN)).toBe(4)
    expect(niceMax(-3)).toBe(4)
  })

  test('for every value up to 5000: at or above it, under twice it, with a whole half-way line', () => {
    for (let v = 1; v <= 5000; v++) {
      const top = niceMax(v)
      expect(top).toBeGreaterThanOrEqual(v)
      expect(Number.isInteger(top / 2), `${v} -> ${top}`).toBe(true)
      if (v > 4) expect(top, `${v} -> ${top}`).toBeLessThan(2 * v)
    }
  })
})
