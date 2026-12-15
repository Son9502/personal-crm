/** A small force layout for the connections graph: people push each other apart, links
 *  pull them together, and everything drifts gently to the middle. Deterministic (the
 *  same graph lays out the same way), and done once, not animated. */

export interface Pos { x: number; y: number }

export interface LayoutEdge {
  a: string
  b: string
  /** How hard the link pulls (1 = a normal link; the faint "you know them" ones are weaker). */
  strength: number
  /** Its resting length. */
  length: number
}

export function layout(ids: string[], edges: LayoutEdge[], pinned: string | null,
  width: number, height: number, rounds = 300): Map<string, Pos> {
  const cx = width / 2
  const cy = height / 2
  const pos = new Map<string, Pos>()
  const golden = Math.PI * (3 - Math.sqrt(5))
  ids.forEach((id, i) => {
    if (id === pinned) { pos.set(id, { x: cx, y: cy }); return }
    const r = 40 * Math.sqrt(i + 1)
    pos.set(id, { x: cx + r * Math.cos(i * golden), y: cy + r * Math.sin(i * golden) })
  })
  const n = ids.length
  if (n < 2) return pos
  const area = width * height
  const k = Math.sqrt(area / n) * 0.6           // the ideal spacing
  let temp = width / 8
  const disp = new Map<string, Pos>()
  for (let round = 0; round < rounds; round++) {
    for (const id of ids) disp.set(id, { x: 0, y: 0 })
    for (let i = 0; i < n; i++) {
      const a = pos.get(ids[i])!
      const da = disp.get(ids[i])!
      for (let j = i + 1; j < n; j++) {
        const b = pos.get(ids[j])!
        const db = disp.get(ids[j])!
        let dx = a.x - b.x
        let dy = a.y - b.y
        let d2 = dx * dx + dy * dy
        if (d2 < 0.01) { dx = 0.1 * (i - j); dy = 0.1; d2 = dx * dx + dy * dy }
        const f = (k * k) / d2
        da.x += dx * f; da.y += dy * f
        db.x -= dx * f; db.y -= dy * f
      }
    }
    for (const e of edges) {
      const a = pos.get(e.a)
      const b = pos.get(e.b)
      if (!a || !b) continue
      const dx = a.x - b.x
      const dy = a.y - b.y
      const d = Math.max(Math.sqrt(dx * dx + dy * dy), 0.1)
      const f = ((d - e.length) / d) * 0.5 * e.strength
      const da = disp.get(e.a)!
      const db = disp.get(e.b)!
      da.x -= dx * f; da.y -= dy * f
      db.x += dx * f; db.y += dy * f
    }
    for (const id of ids) {
      if (id === pinned) continue
      const p = pos.get(id)!
      const d = disp.get(id)!
      d.x += (cx - p.x) * 0.02                 // a gentle pull to the middle
      d.y += (cy - p.y) * 0.02
      const len = Math.sqrt(d.x * d.x + d.y * d.y)
      if (len > 0) {
        const step = Math.min(len, temp)
        p.x += (d.x / len) * step
        p.y += (d.y / len) * step
      }
    }
    temp = Math.max(temp * 0.985, 0.5)
  }
  // Fit it in the frame around the middle (you stay in the centre), with room for names.
  const margin = 50
  let far = { x: 1, y: 1 }
  for (const p of pos.values()) far = { x: Math.max(far.x, Math.abs(p.x - cx)), y: Math.max(far.y, Math.abs(p.y - cy)) }
  const s = Math.min((cx - margin) / far.x, (cy - margin) / far.y, 1.5)
  for (const p of pos.values()) { p.x = cx + (p.x - cx) * s; p.y = cy + (p.y - cy) * s }
  return pos
}

/** Stretch (scale > 1) or squeeze (< 1) the map around a centre, in place. Names keep
 *  their size, so the gaps between them grow or shrink (the Spacing choice). */
export function stretch(pos: Map<string, Pos>, cx: number, cy: number, scale: number): void {
  for (const p of pos.values()) { p.x = cx + (p.x - cx) * scale; p.y = cy + (p.y - cy) * scale }
}

export interface Size { w: number; h: number }

/** Nudge boxes (names drawn inside their node) apart until none overlap, keeping the
 *  pinned one (you) where it is. Changes pos in place. */
export function separate(pos: Map<string, Pos>, sizes: Map<string, Size>, pinned: string | null,
  gap = 8, rounds = 80): void {
  const ids = [...pos.keys()]
  for (let round = 0; round < rounds; round++) {
    let moved = false
    for (let i = 0; i < ids.length; i++) {
      for (let j = i + 1; j < ids.length; j++) {
        const a = pos.get(ids[i])!
        const b = pos.get(ids[j])!
        const sa = sizes.get(ids[i]) ?? { w: 20, h: 20 }
        const sb = sizes.get(ids[j]) ?? { w: 20, h: 20 }
        const dx = b.x - a.x
        const dy = b.y - a.y
        const ox = (sa.w + sb.w) / 2 + gap - Math.abs(dx)
        const oy = (sa.h + sb.h) / 2 + gap - Math.abs(dy)
        if (ox <= 0 || oy <= 0) continue
        moved = true
        // Push along whichever way needs less (sideways moves are cheaper: boxes are wide).
        const alongX = ox < oy * 1.5
        const push = (alongX ? ox : oy) / 2 + 0.5
        const sx = alongX ? (dx === 0 ? (i % 2 ? 1 : -1) : Math.sign(dx)) : 0
        const sy = alongX ? 0 : (dy === 0 ? (j % 2 ? 1 : -1) : Math.sign(dy))
        const aFixed = ids[i] === pinned
        const bFixed = ids[j] === pinned
        const ka = aFixed ? 0 : bFixed ? 2 : 1
        const kb = bFixed ? 0 : aFixed ? 2 : 1
        a.x -= sx * push * ka; a.y -= sy * push * ka
        b.x += sx * push * kb; b.y += sy * push * kb
      }
    }
    if (!moved) return
  }
}

/** The smallest box holding every node, with its size. */
export function bounds(pos: Iterable<[string, Pos]>, sizes: Map<string, Size>) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const [id, p] of pos) {
    const s = sizes.get(id) ?? { w: 20, h: 20 }
    x0 = Math.min(x0, p.x - s.w / 2); x1 = Math.max(x1, p.x + s.w / 2)
    y0 = Math.min(y0, p.y - s.h / 2); y1 = Math.max(y1, p.y + s.h / 2)
  }
  return { x0, y0, x1, y1 }
}
