import { useRef, useState } from 'react'

const SKIP = 10   // seconds

function clock(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '0:00'
  const s = Math.floor(seconds)
  const m = Math.floor(s / 60)
  const h = Math.floor(m / 60)
  const pad = (n: number) => String(n).padStart(2, '0')
  return h ? `${h}:${pad(m % 60)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`
}

/** A video or audio file with big, labelled buttons: back to the start, back 10 seconds,
 *  play / pause, forward 10 seconds, a bar to jump anywhere, and full screen for a video.
 *  Give it key={src} so a changed file starts over. */
export default function MediaPlayer({ src, kind, label }: { src: string; kind: 'video' | 'audio'; label: string }) {
  const media = useRef<HTMLVideoElement & HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [at, setAt] = useState(0)
  const [length, setLength] = useState(0)

  function el() { return media.current }
  function toggle() {
    const m = el()
    if (!m) return
    if (m.paused || m.ended) void m.play().catch(() => setPlaying(false))
    else m.pause()
  }
  function jump(to: number) {
    const m = el()
    if (!m) return
    m.currentTime = Math.min(Math.max(to, 0), Number.isFinite(m.duration) ? m.duration : to)
    setAt(m.currentTime)
  }

  const events = {
    onPlay: () => setPlaying(true),
    onPause: () => setPlaying(false),
    onEnded: () => setPlaying(false),
    onTimeUpdate: () => setAt(el()?.currentTime ?? 0),
    onLoadedMetadata: () => setLength(el()?.duration ?? 0),
    onDurationChange: () => setLength(el()?.duration ?? 0),
  }

  return (
    <div className={`player player-${kind}`}>
      {kind === 'video'
        ? <video ref={media} className="player-screen" src={src} preload="metadata" playsInline
            aria-label={label} onClick={toggle} {...events} />
        : <audio ref={media} src={src} preload="metadata" aria-label={label} {...events} />}
      <div className="player-controls" role="group" aria-label={`${kind === 'video' ? 'Video' : 'Audio'} controls`}>
        <button type="button" onClick={() => jump(0)} title="Back to the start" aria-label="Back to the start">⏮</button>
        <button type="button" onClick={() => jump(at - SKIP)} title={`Back ${SKIP} seconds`}
          aria-label={`Back ${SKIP} seconds`}>⏪ {SKIP}</button>
        <button type="button" className="primary player-play" onClick={toggle}
          aria-label={playing ? 'Pause' : 'Play'}>{playing ? '⏸ Pause' : '▶ Play'}</button>
        <button type="button" onClick={() => jump(at + SKIP)} title={`Forward ${SKIP} seconds`}
          aria-label={`Forward ${SKIP} seconds`}>{SKIP} ⏩</button>
        {kind === 'video' && (
          <button type="button" title="Full screen" aria-label="Full screen"
            onClick={() => void el()?.requestFullscreen?.().catch(() => {})}>⛶</button>
        )}
      </div>
      <div className="player-seek">
        <input type="range" min={0} max={length || 0} step={0.1} value={Math.min(at, length || 0)}
          disabled={!length} aria-label="Position" onChange={(e) => jump(Number(e.target.value))} />
        <span className="muted small player-time">{clock(at)} / {clock(length)}</span>
      </div>
    </div>
  )
}
