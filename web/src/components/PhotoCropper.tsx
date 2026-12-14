import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'

const VIEW = 280        // the frame on screen, in CSS pixels
const OUT = 512         // the photo made, in pixels (what Carmen keeps at most)
const MAX_ZOOM = 5

interface Pos { x: number; y: number }

/** Choose which part of a picture is their photo: drag it, zoom (slider, scroll, pinch or
 *  + / −), arrow keys to nudge. The circle shows what lists will show. */
export default function PhotoCropper({ src, name, busy, error, onCancel, onUse, onUseAsIs }: {
  src: string; name: string; busy: boolean; error: string | null
  onCancel: () => void; onUse: (photo: Blob) => void; onUseAsIs?: () => void
}) {
  const img = useRef<HTMLImageElement | null>(null)
  const frame = useRef<HTMLDivElement | null>(null)
  const drag = useRef<{ x: number; y: number } | null>(null)
  const [size, setSize] = useState<{ w: number; h: number } | null>(null)
  const [failed, setFailed] = useState(false)
  const [zoom, setZoom] = useState(1)
  const [pos, setPos] = useState<Pos>({ x: 0, y: 0 })

  const scale = useCallback((z: number) => (size ? (VIEW / Math.min(size.w, size.h)) * z : 1), [size])
  const clamp = useCallback((p: Pos, z: number): Pos => {
    if (!size) return p
    const s = scale(z)
    return { x: Math.min(0, Math.max(VIEW - size.w * s, p.x)), y: Math.min(0, Math.max(VIEW - size.h * s, p.y)) }
  }, [size, scale])

  // Zoom keeping the middle of the frame where it is.
  const zoomRef = useRef(1)
  const zoomTo = useCallback((z: number) => {
    const old = zoomRef.current
    const next = Math.min(MAX_ZOOM, Math.max(1, z))
    zoomRef.current = next
    setZoom(next)
    setPos((p) => {
      const cx = (VIEW / 2 - p.x) / scale(old)
      const cy = (VIEW / 2 - p.y) / scale(old)
      return clamp({ x: VIEW / 2 - cx * scale(next), y: VIEW / 2 - cy * scale(next) }, next)
    })
  }, [scale, clamp])

  function loaded() {
    const el = img.current
    if (!el) return
    const w = el.naturalWidth
    const h = el.naturalHeight
    const s = VIEW / Math.min(w, h)
    setSize({ w, h })
    zoomRef.current = 1
    setZoom(1)
    setPos({ x: (VIEW - w * s) / 2, y: (VIEW - h * s) / 2 })
  }

  useEffect(() => {
    const el = frame.current
    if (!el) return
    const onWheel = (e: globalThis.WheelEvent) => {
      e.preventDefault()
      zoomTo(zoomRef.current * Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.002)))
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [zoomTo])
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => { if (e.key === 'Escape' && !busy) onCancel() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [busy, onCancel])

  function down(e: PointerEvent<HTMLDivElement>) {
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = { x: e.clientX, y: e.clientY }
  }
  function move(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current
    if (!d) return
    const dx = e.clientX - d.x
    const dy = e.clientY - d.y
    drag.current = { x: e.clientX, y: e.clientY }
    setPos((p) => clamp({ x: p.x + dx, y: p.y + dy }, zoom))
  }

  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    const step = e.shiftKey ? 40 : 10
    const moves: Record<string, Pos> = { ArrowLeft: { x: step, y: 0 }, ArrowRight: { x: -step, y: 0 },
      ArrowUp: { x: 0, y: step }, ArrowDown: { x: 0, y: -step } }
    if (moves[e.key]) {
      e.preventDefault()
      setPos((p) => clamp({ x: p.x + moves[e.key].x, y: p.y + moves[e.key].y }, zoom))
    } else if (e.key === '+' || e.key === '=') { e.preventDefault(); zoomTo(zoom * 1.15) }
    else if (e.key === '-' || e.key === '_') { e.preventDefault(); zoomTo(zoom / 1.15) }
  }

  function use() {
    const el = img.current
    if (!el || !size) return
    const s = scale(zoom)
    const canvas = document.createElement('canvas')
    const side = Math.min(OUT, Math.round(VIEW / s))     // never blow a small picture up
    canvas.width = side
    canvas.height = side
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(el, -pos.x / s, -pos.y / s, VIEW / s, VIEW / s, 0, 0, side, side)
    canvas.toBlob((blob) => { if (blob) onUse(blob) }, 'image/jpeg', 0.92)
  }

  const s = scale(zoom)
  return (
    <div className="modal-backdrop" onPointerDown={(e) => { if (e.target === e.currentTarget && !busy) onCancel() }}>
      <div className="card stack cropper" role="dialog" aria-modal="true" aria-label={`${name}’s photo`}>
        <h2>{name}’s photo</h2>
        {failed ? (
          <p className="muted">This browser can’t show that picture to adjust it (a HEIC, in a browser other than
            Safari?). {onUseAsIs ? 'You can use it as it is: lists show its middle.' : ''}</p>
        ) : (
          <>
            <div ref={frame} className="cropper-frame" style={{ width: VIEW, height: VIEW }} tabIndex={0}
              aria-label="Drag to move the picture; arrow keys nudge it, + and − zoom"
              onPointerDown={down} onPointerMove={move} onPointerUp={() => { drag.current = null }} onKeyDown={onKey}>
              <img ref={img} src={src} alt="" draggable={false} onLoad={loaded} onError={() => setFailed(true)}
                style={size ? { left: pos.x, top: pos.y, width: size.w * s, height: size.h * s } : { opacity: 0 }} />
              <div className="cropper-ring" aria-hidden="true" />
            </div>
            <div className="cropper-zoom">
              <button type="button" className="link" aria-label="Zoom out" onClick={() => zoomTo(zoom / 1.2)}>−</button>
              <input type="range" min={1} max={MAX_ZOOM} step={0.01} value={zoom} aria-label="Zoom"
                onChange={(e) => zoomTo(Number(e.target.value))} />
              <button type="button" className="link" aria-label="Zoom in" onClick={() => zoomTo(zoom * 1.2)}>+</button>
            </div>
            <p className="muted small">Drag to move it, zoom to fit their face in the circle.</p>
          </>
        )}
        {error && <p className="error">{error}</p>}
        <div className="actions">
          <button type="button" disabled={busy} onClick={onCancel}>Cancel</button>
          {failed
            ? onUseAsIs && <button type="button" className="primary" disabled={busy} onClick={onUseAsIs}>Use it as it is</button>
            : <button type="button" className="primary" disabled={busy || !size} onClick={use}>
              {busy ? 'Saving…' : 'Use photo'}</button>}
        </div>
      </div>
    </div>
  )
}
