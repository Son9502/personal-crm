import { describe, expect, test } from 'vitest'
import { SPACINGS } from './connectionsShared.ts'
import { bounds, layout, separate, stretch, type LayoutEdge, type Pos, type Size } from './graphLayout.ts'

const W = 900
const H = 600
const ids = ['me', 'a', 'b', 'c', 'd', 'e', 'f', 'g']
const edges: LayoutEdge[] = [
  ...ids.slice(1).map((id) => ({ a: 'me', b: id, strength: 0.15, length: 260 })),
  { a: 'a', b: 'b', strength: 1, length: 120 },
  { a: 'c', b: 'd', strength: 1, length: 120 },
]
const sizes = new Map<string, Size>(ids.map((id) => [id, { w: 90, h: 28 }]))

function overlaps(pos: Map<string, Pos>, gap = 0): number {
  const keys = [...pos.keys()]
  let n = 0
  for (let i = 0; i < keys.length; i++) {
    for (let j = i + 1; j < keys.length; j++) {
      const a = pos.get(keys[i])!, b = pos.get(keys[j])!
      const sa = sizes.get(keys[i])!, sb = sizes.get(keys[j])!
      if (Math.abs(a.x - b.x) < (sa.w + sb.w) / 2 + gap - 0.01
        && Math.abs(a.y - b.y) < (sa.h + sb.h) / 2 + gap - 0.01) n++
    }
  }
  return n
}

function meanDistance(pos: Map<string, Pos>): number {
  const ps = [...pos.values()]
  let sum = 0, n = 0
  for (let i = 0; i < ps.length; i++) {
    for (let j = i + 1; j < ps.length; j++) { sum += Math.hypot(ps[i].x - ps[j].x, ps[i].y - ps[j].y); n++ }
  }
  return sum / n
}

/** What the Connections page does for one Spacing choice. */
function place(scale: number): Map<string, Pos> {
  const pos = layout(ids, edges, 'me', W, H)
  stretch(pos, W / 2, H / 2, scale)
  separate(pos, sizes, 'me', 8 * scale)
  return pos
}

describe('layout', () => {
  test('the same graph lays out the same way', () => {
    expect([...layout(ids, edges, 'me', W, H)]).toEqual([...layout(ids, edges, 'me', W, H)])
  })

  test('you stay in the middle and everyone fits in the frame', () => {
    const pos = layout(ids, edges, 'me', W, H)
    expect(pos.get('me')).toEqual({ x: W / 2, y: H / 2 })
    for (const p of pos.values()) {
      expect(p.x).toBeGreaterThanOrEqual(0); expect(p.x).toBeLessThanOrEqual(W)
      expect(p.y).toBeGreaterThanOrEqual(0); expect(p.y).toBeLessThanOrEqual(H)
    }
  })

  test('linked people end up closer than unlinked ones', () => {
    const pos = layout(ids, edges, 'me', W, H)
    const d = (x: string, y: string) => Math.hypot(pos.get(x)!.x - pos.get(y)!.x, pos.get(x)!.y - pos.get(y)!.y)
    expect(d('a', 'b')).toBeLessThan(d('a', 'd'))
  })

  test('one person or nobody needs no layout', () => {
    expect(layout([], [], null, W, H).size).toBe(0)
    expect(layout(['me'], [], 'me', W, H).get('me')).toEqual({ x: W / 2, y: H / 2 })
  })
})

describe('stretch', () => {
  test('scales distances from the centre and leaves the centre alone', () => {
    const pos = new Map<string, Pos>([['me', { x: 100, y: 100 }], ['a', { x: 150, y: 80 }]])
    stretch(pos, 100, 100, 2)
    expect(pos.get('me')).toEqual({ x: 100, y: 100 })
    expect(pos.get('a')).toEqual({ x: 200, y: 60 })
  })
})

describe('separate', () => {
  test('boxes on top of each other are pushed apart, you stay put', () => {
    const pos = new Map<string, Pos>(ids.map((id) => [id, { x: 300, y: 300 }]))
    separate(pos, sizes, 'me', 8, 400)
    expect(overlaps(pos)).toBe(0)
    expect(pos.get('me')).toEqual({ x: 300, y: 300 })
  })

  test('boxes already apart are not moved', () => {
    const pos = new Map<string, Pos>([['a', { x: 0, y: 0 }], ['b', { x: 500, y: 0 }]])
    separate(pos, sizes, null)
    expect(pos.get('a')).toEqual({ x: 0, y: 0 })
    expect(pos.get('b')).toEqual({ x: 500, y: 0 })
  })
})

describe('Spacing', () => {
  const scale = (key: string) => SPACINGS.find((s) => s.key === key)!.scale

  test('dense < normal < spread', () => {
    const dense = meanDistance(place(scale('dense')))
    const normal = meanDistance(place(scale('normal')))
    const spread = meanDistance(place(scale('spread')))
    expect(dense).toBeLessThan(normal)
    expect(normal).toBeLessThan(spread)
  })

  test('no names overlap at any spacing', () => {
    for (const s of SPACINGS) expect(overlaps(place(s.scale)), s.key).toBe(0)
  })
})

describe('bounds', () => {
  test('the box around every node, names included', () => {
    const pos: [string, Pos][] = [['a', { x: 0, y: 0 }], ['b', { x: 100, y: 50 }]]
    expect(bounds(pos, sizes)).toEqual({ x0: -45, y0: -14, x1: 145, y1: 64 })
  })
})
