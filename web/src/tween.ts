import { useLayoutEffect, useRef, useState } from 'react'
import type { Pos } from './graphLayout.ts'

/** How long the graph takes to glide to a new layout. */
export const TWEEN_MS = 350

/** Starts quickly and settles gently (ease-out cubic). 0 → 0, 1 → 1. */
export function easeOut(t: number): number {
  const c = Math.min(1, Math.max(0, t))
  return 1 - (1 - c) ** 3
}

/** Each position `t` of the way from where it was to where it's going. Someone new to
 *  the layout (no `from`) is just where they're going; someone gone is dropped. */
export function between(from: Map<string, Pos>, to: Map<string, Pos>, t: number): Map<string, Pos> {
  const out = new Map<string, Pos>()
  for (const [id, b] of to) {
    const a = from.get(id)
    out.set(id, a ? { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t } : b)
  }
  return out
}

/** Whether the person asked their system for less motion. */
export function reducedMotion(): boolean {
  return typeof window !== 'undefined' && Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
}

/** The layout to draw: when `target` changes, glides there from what's on screen over
 *  `ms`. The first layout (nothing on screen yet) and reduced motion jump straight there.
 *  A change mid-glide carries on from where things are. */
export function useTweened(target: Map<string, Pos>, ms = TWEEN_MS): Map<string, Pos> {
  const [shown, setShown] = useState(target)
  const onScreen = useRef(target)
  useLayoutEffect(() => {
    const from = onScreen.current
    if (from === target) return
    if (from.size === 0 || ms <= 0 || reducedMotion()) {
      onScreen.current = target
      // oxlint-disable-next-line react/set-state-in-effect
      setShown(target)
      return
    }
    let frame = 0
    const start = performance.now()
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / ms)
      const m = t >= 1 ? target : between(from, target, easeOut(t))
      onScreen.current = m
      setShown(m)
      if (t < 1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [target, ms])
  return shown
}
