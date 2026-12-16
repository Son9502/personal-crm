import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent, type PointerEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, del, get, patch, post, put } from '../api.ts'
import Avatar from '../components/Avatar.tsx'
import { Suggestions } from '../components/ConnectionsSection.tsx'
import PersonSelect from '../components/PersonSelect.tsx'
import StartGroup from '../components/StartGroup.tsx'
import { fillCircle, LINK_KINDS, personOptions, SPACINGS, type Spacing } from '../connectionsShared.ts'
import { bounds, layout, separate, stretch, type LayoutEdge, type Pos, type Size } from '../graphLayout.ts'
import { todayIso } from '../dates.ts'
import { useTweened } from '../tween.ts'
import { fmtDay } from '../prefs.ts'
import type { Contact, ConnectionsGraph, GraphEdge, GraphEdgeKind, GraphNode, LinkKind, NamedCircle } from '../types.ts'
import { useAction } from '../useAction.ts'

const W = 1000
const H = 640
const LEGEND: { kind: GraphEdgeKind | 'suggested'; label: string }[] = [
  { kind: 'met', label: 'Met through' },
  { kind: 'family', label: 'Family' },
  { kind: 'friends', label: 'Friends' },
  { kind: 'close', label: 'Close friends' },
  { kind: 'work', label: 'Work' },
  { kind: 'acquaintances', label: 'Acquaintances' },
  { kind: 'other', label: 'Other' },
  { kind: 'member', label: 'In a group chat' },
  { kind: 'at', label: 'At an event' },
  { kind: 'you', label: 'You know them' },
  { kind: 'suggested', label: 'Suggested' },
]
/** "Your circles", in this order. */
const CIRCLE_KINDS: { kind: ConnectionsGraph['circles'][number]['kind']; title: string }[] = [
  { kind: 'custom', title: 'Yours' },
  { kind: 'family', title: 'Families' },
  { kind: 'through', title: 'Introduced by' },
  { kind: 'group', title: 'Group chats' },
  { kind: 'event', title: 'Events' },
  { kind: 'tag', title: 'Tags' },
]

type Show = 'all' | 'groups' | 'events' | 'people'
const SHOWS: { key: Show; label: string }[] = [
  { key: 'all', label: 'People, group chats and events' },
  { key: 'groups', label: 'People and group chats' },
  { key: 'events', label: 'People and events' },
  { key: 'people', label: 'People only' },
]

const SPACING_KEY = 'connections:spacing'
const KEY_OPEN = 'connections:key-open'   // the key to the lines, over the graph: closed until you open it
function loadSpacing(): Spacing {
  try {
    const v = localStorage.getItem(SPACING_KEY)
    return v === 'dense' || v === 'spread' ? v : 'normal'
  } catch { return 'normal' }
}

const key = (id: number | string) => String(id)
const PHRASES: Record<LinkKind, string> = {
  family: 'is family of', friends: 'is friends with', close: 'is close friends with', work: 'works with',
  acquaintances: 'is an acquaintance of', other: 'knows',
}
const MAX_LABEL = 18

function label(n: GraphNode): string {
  return n.name.length > MAX_LABEL ? `${n.name.slice(0, MAX_LABEL - 1).trimEnd()}…` : n.name
}

/** Each node has its name inside: people are ovals, group chats squares, events diamonds,
 *  each wide enough for the name. */
function sizeOf(n: GraphNode): Size {
  if (n.kind === 'me') return { w: 76, h: 40 }
  const text = label(n).length * 6.9 + (n.kind === 'person' ? 0 : 14)   // room for the # or ◆
  if (n.kind === 'person') return { w: Math.round(text / 0.9 + 12), h: 32 }      // the name fits across the middle
  if (n.kind === 'event') return { w: Math.round(text / 0.62 + 10), h: 46 }      // a diamond is narrow at the ends
  return { w: Math.round(text + 24), h: 30 }
}

function Shape({ n, w, h }: { n: GraphNode; w: number; h: number }) {
  if (n.kind === 'event') return <polygon className="shape" points={`0,${-h / 2} ${w / 2},0 0,${h / 2} ${-w / 2},0`} />
  if (n.kind === 'group') return <rect className="shape" x={-w / 2} y={-h / 2} width={w} height={h} rx={2} />
  return <ellipse className="shape" rx={w / 2} ry={h / 2} />
}

interface View { x: number; y: number; k: number }
const MIN_K = 0.2
const MAX_K = 4
const clampK = (k: number) => Math.min(MAX_K, Math.max(MIN_K, k))

/** Who you met through whom, and who knows whom, drawn as a graph. */
export default function Connections() {
  const [data, setData] = useState<ConnectionsGraph | null>(null)
  const [contacts, setContacts] = useState<Contact[]>([])
  const [error, setError] = useState<string | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const [params] = useSearchParams()
  const [selected, setSelected] = useState<string | null>(params.get('focus'))
  const [circle, setCircle] = useState<string | null>(params.get('circle') ? `circle-${params.get('circle')}` : null)
  const [q, setQ] = useState('')
  const [tag, setTag] = useState('')
  const [show, setShow] = useState<Show>('all')
  const [suggested, setSuggested] = useState(true)
  const [shade, setShade] = useState(true)   // a soft area behind each family
  const [spacing, setSpacing] = useState<Spacing>(loadSpacing)
  const [keyOpen, setKeyOpen] = useState(() => { try { return localStorage.getItem(KEY_OPEN) === '1' } catch { return false } })
  const [adding, setAdding] = useState<number | null | false>(false)   // false: closed; a number: from them
  const [editing, setEditing] = useState<number | 'new' | null>(null)  // a named circle (its id), or a new one
  const [messaging, setMessaging] = useState<number | null>(null)       // writing to a named circle (its id)
  const [grouping, setGrouping] = useState<number | null>(null)         // a group chat with a named circle (its id)
  const [moved, setMoved] = useState<Map<string, Pos>>(new Map())
  const [view, setView] = useState<View | null>(null)                // null: fit everything in
  const svg = useRef<SVGSVGElement | null>(null)
  const drag = useRef<{ node: string | null; x: number; y: number; moved: boolean } | null>(null)

  const load = useCallback(async () => {
    try {
      const [g, cs] = await Promise.all([get<ConnectionsGraph>('/connections'), get<Contact[]>('/contacts')])
      setData(g); setContacts(cs); setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load connections')
    }
  }, [])
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void load() }, [load])

  const done = (m: string | null) => { setFlash(m); setAdding(false); void load() }

  const nodes = useMemo(() => (data?.nodes ?? []).filter((n) =>
    (n.kind !== 'group' || show === 'all' || show === 'groups') && (n.kind !== 'event' || show === 'all' || show === 'events')),
  [data, show])
  const edges = useMemo(() => {
    const shown = new Set(nodes.map((n) => key(n.id)))
    return (data?.edges ?? []).filter((e) => shown.has(key(e.a)) && shown.has(key(e.b)))
  }, [data, nodes])
  const me = nodes.find((n) => n.kind === 'me')
  const sizes = useMemo(() => new Map(nodes.map((n) => [key(n.id), sizeOf(n)])), [nodes])

  const placed = useMemo(() => {
    const scale = SPACINGS.find((s) => s.key === spacing)?.scale ?? 1
    const le: LayoutEdge[] = edges.map((e) => ({
      a: key(e.a), b: key(e.b),
      strength: e.kind === 'you' ? 0.15 : e.kind === 'member' || e.kind === 'at' ? 0.5 : 1,
      length: e.kind === 'you' ? 260 : e.kind === 'member' || e.kind === 'at' ? 90 : 120,
    }))
    const pinned = me ? key(me.id) : null
    const pos = layout(nodes.map((n) => key(n.id)), le, pinned, W, H)
    // Spacing stretches (or squeezes) the map around you; names stay the same size, so
    // the gaps between them grow or shrink. Then nothing is left overlapping.
    stretch(pos, W / 2, H / 2, scale)
    separate(pos, sizes, pinned, 8 * scale)
    return pos
  }, [nodes, edges, me, sizes, spacing])
  // A new layout (another spacing, a new link) glides into place rather than jumping.
  const shown = useTweened(placed)
  const at = (id: string): Pos => moved.get(id) ?? shown.get(id) ?? placed.get(id) ?? { x: W / 2, y: H / 2 }

  // The view that fits everything (with a margin), used until you zoom or pan. It follows
  // the glide, so the map zooms out (or in) as it spreads (or packs).
  const fit = useMemo((): View => {
    if (shown.size === 0) return { x: 0, y: 0, k: 1 }
    const b = bounds(shown.entries(), sizes)
    // room around the edges for the shading behind families and its name
    const pad = 2 * (HULL_PAD + 10)
    const k = clampK(Math.min((W - 40) / (b.x1 - b.x0 + pad), (H - 40) / (b.y1 - b.y0 + pad + 16), 1.4))
    return { k, x: W / 2 - ((b.x0 + b.x1) / 2) * k, y: H / 2 - ((b.y0 + b.y1) / 2) * k }
  }, [shown, sizes])
  const v = view ?? fit
  const fitRef = useRef(fit)
  useEffect(() => { fitRef.current = fit }, [fit])

  const zoomAt = useCallback((px: number, py: number, factor: number) => {
    setView((prev) => {
      const cur = prev ?? fitRef.current
      const k = clampK(cur.k * factor)
      return { k, x: px - ((px - cur.x) / cur.k) * k, y: py - ((py - cur.y) / cur.k) * k }
    })
  }, [])
  const pan = (dx: number, dy: number) => setView((prev) => {
    const cur = prev ?? fitRef.current
    return { ...cur, x: cur.x + dx, y: cur.y + dy }
  })

  // The wheel (and a trackpad pinch) zooms around the pointer. React's wheel listener can't
  // stop the page scrolling, so this one is added by hand.
  const hasGraph = Boolean(data && data.people > 0)
  useEffect(() => {
    const el = svg.current
    if (!el) return
    const onWheel = (e: globalThis.WheelEvent) => {
      e.preventDefault()
      const rect = el.getBoundingClientRect()
      const s = W / rect.width
      const step = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY
      zoomAt((e.clientX - rect.left) * s, (e.clientY - rect.top) * s, Math.exp(-step * (e.ctrlKey ? 0.01 : 0.002)))
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [hasGraph, zoomAt])

  function centerOn(id: string) {
    const p = at(id)
    const k = Math.max(v.k, 1)
    setView({ k, x: W / 2 - p.x * k, y: H / 2 - p.y * k })
  }

  const byId = useMemo(() => new Map(nodes.map((n) => [key(n.id), n])), [nodes])
  const tags = useMemo(() => [...new Set(nodes.flatMap((n) => n.tags))].sort(), [nodes])
  const needle = q.trim().toLowerCase()
  const circleIds = useMemo(() => {
    const c = data?.circles.find((x) => x.key === circle)
    return c ? new Set([...c.members.map(String), key(c.id)]) : null
  }, [data, circle])
  const neighbours = useMemo(() => {
    if (!selected) return null
    const out = new Set([selected])
    for (const e of edges) {
      if (e.kind === 'you') continue
      if (key(e.a) === selected) out.add(key(e.b))
      if (key(e.b) === selected) out.add(key(e.a))
    }
    return out
  }, [selected, edges])

  function lit(n: GraphNode): boolean {
    const id = key(n.id)
    if (neighbours) return neighbours.has(id)
    if (circleIds) return circleIds.has(id)
    if (needle) return n.name.toLowerCase().includes(needle)
    if (tag) return n.tags.includes(tag) || n.kind === 'me'
    return true
  }

  // ----- drag, pan and keys -----

  function scale(): number {
    const rect = svg.current?.getBoundingClientRect()
    return rect ? W / rect.width : 1
  }

  function down(e: PointerEvent<SVGElement>, node: string | null) {
    e.stopPropagation()
    ;(e.currentTarget as Element).setPointerCapture?.(e.pointerId)
    drag.current = { node, x: e.clientX, y: e.clientY, moved: false }
  }

  function move(e: PointerEvent<SVGElement>) {
    const d = drag.current
    if (!d) return
    const dx = e.clientX - d.x
    const dy = e.clientY - d.y
    if (!d.moved && Math.abs(dx) + Math.abs(dy) < 3) return
    d.moved = true
    d.x = e.clientX; d.y = e.clientY
    const s = scale()
    if (d.node) {
      const p = at(d.node)
      setMoved(new Map(moved).set(d.node, { x: p.x + (dx * s) / v.k, y: p.y + (dy * s) / v.k }))
    } else {
      pan(dx * s, dy * s)
    }
  }

  function up() {
    const d = drag.current
    drag.current = null
    if (d && !d.moved) {
      if (d.node) { setSelected(d.node === selected ? null : d.node); setCircle(null) } else setSelected(null)
    }
  }

  function onKey(e: KeyboardEvent<SVGSVGElement>) {
    const stepPan = 60
    const handled = (() => {
      switch (e.key) {
        case 'ArrowLeft': pan(stepPan, 0); return true
        case 'ArrowRight': pan(-stepPan, 0); return true
        case 'ArrowUp': pan(0, stepPan); return true
        case 'ArrowDown': pan(0, -stepPan); return true
        case '+': case '=': zoomAt(W / 2, H / 2, 1.25); return true
        case '-': case '_': zoomAt(W / 2, H / 2, 0.8); return true
        case '0': setView(null); return true
        case 'Escape': setSelected(null); setCircle(null); return true
        default: return false
      }
    })()
    if (handled) e.preventDefault()
  }

  if (error && !data) return <main className="page"><p className="error">{error}</p></main>
  if (!data) return <main className="page"><p className="muted">Loading…</p></main>

  const sel = selected ? byId.get(selected) ?? null : null
  const suggestedEdges = suggested ? data.suggestions.slice(0, 20).filter((s) => byId.has(String(s.a.id)) && byId.has(String(s.b.id))) : []

  return (
    <main className="page page-wide">
      <div className="cg-head">
        <div>
          <h1>Connections</h1>
          <p className="muted">Who you met through whom, and the circles your people form. {data.people} people,
            {' '}{data.links} links.</p>
        </div>
        <div className="cg-controls">
          <input id="cg-search" type="search" value={q} placeholder="Find on the graph" aria-label="Find on the graph (Enter goes to them)"
            onChange={(e) => { setQ(e.target.value); setSelected(null) }}
            onKeyDown={(e) => {
              if (e.key !== 'Enter') return
              e.preventDefault()
              const hit = nodes.find((n) => n.kind !== 'me' && n.name.toLowerCase().includes(needle))
              if (hit) { setSelected(key(hit.id)); centerOn(key(hit.id)) }
            }} />
          <select aria-label="Show" value={show} onChange={(e) => setShow(e.target.value as Show)}>
            {SHOWS.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
          {tags.length > 0 && (
            <select aria-label="Tag" value={tag} onChange={(e) => { setTag(e.target.value); setSelected(null) }}>
              <option value="">Any tag</option>
              {tags.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          )}
          <button className="primary" onClick={() => setAdding(adding === false ? null : false)}>
            {adding === false ? 'Add a connection' : 'Cancel'}</button>
        </div>
      </div>
      {flash && <p className="ok" role="status">{flash}</p>}
      {adding !== false && <AddLink contacts={contacts} from={adding} onDone={done} />}

      <div className="cg-layout">
        <section className="card cg-canvas">
          <div className="cg-options small">
            <div className="seg" role="group" aria-label="Spacing">
              {SPACINGS.map((s) => (
                <button key={s.key} type="button" aria-pressed={spacing === s.key} className={spacing === s.key ? 'on' : ''}
                  onClick={() => {
                    // a new layout: drop where you'd dragged people to, and fit it all in again
                    setSpacing(s.key); setMoved(new Map()); setView(null)
                    try { localStorage.setItem(SPACING_KEY, s.key) } catch { /* storage off */ }
                  }}>{s.label}</button>
              ))}
            </div>
            <label className="check">
              <input type="checkbox" checked={shade} onChange={(e) => setShade(e.target.checked)} />
              Shade families
            </label>
            <label className="check">
              <input type="checkbox" checked={suggested} onChange={(e) => setSuggested(e.target.checked)} />
              Suggested links
            </label>
          </div>
          {data.people === 0 ? (
            <div className="cg-empty">
              <p><strong>No connections yet.</strong></p>
              <p className="muted">Say who introduced you to someone, how you know someone, or who knows whom:
                {' '}<strong>Add a connection</strong> above, or People &amp; gifts on anyone’s page.
                {data.suggestions.length > 0 && ' Or start with the suggestions.'}</p>
            </div>
          ) : (
            <div className="cg-frame">
              <svg ref={svg} viewBox={`0 0 ${W} ${H}`} className="cg-svg" role="img" tabIndex={0}
                aria-label={`Connections graph: ${data.people} people and ${data.links} links. Arrow keys move, + and - zoom, 0 fits.`}
                onPointerDown={(e) => { svg.current?.focus(); down(e, null) }} onPointerMove={move} onPointerUp={up}
                onDoubleClick={(e) => {
                  const rect = svg.current?.getBoundingClientRect()
                  if (rect) zoomAt((e.clientX - rect.left) * scale(), (e.clientY - rect.top) * scale(), 1.6)
                }}
                onKeyDown={onKey}>
                <defs>
                  <marker id="cg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                    <path d="M 0 0 L 10 5 L 0 10 z" className="cg-arrow" />
                  </marker>
                </defs>
                <g transform={`translate(${v.x} ${v.y}) scale(${v.k})`}>
                  {data.circles.filter((c) => c.key === circle || (shade && c.kind === 'family' && !circle)).map((c) => (
                    <Hull key={`h${c.key}`} label={c.name} on={c.key === circle}
                      points={[...c.members.map(String), ...(c.kind === 'family' && c.key === 'family-you' ? [key(c.id)] : [])]
                        .filter((id) => byId.has(id)).map(at)} />
                  ))}
                  {edges.map((e, i) => <Edge key={`e${i}`} e={e} at={at} sizes={sizes}
                    dim={Boolean(neighbours && !(neighbours.has(key(e.a)) && neighbours.has(key(e.b)) && e.kind !== 'you'))
                      || Boolean(!neighbours && circleIds && !(circleIds.has(key(e.a)) && circleIds.has(key(e.b))))} />)}
                  {suggestedEdges.map((s) => {
                    const a = at(String(s.a.id))
                    const b = at(String(s.b.id))
                    return <line key={`s${s.a.id}-${s.b.id}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className="cg-edge k-suggested">
                      <title>Suggested: {s.reasons.join(', ')}</title></line>
                  })}
                  {nodes.map((n) => {
                    const id = key(n.id)
                    const p = at(id)
                    const { w, h } = sizes.get(id)!
                    return (
                      <g key={id} transform={`translate(${p.x} ${p.y})`}
                        className={`cg-node k-${n.kind}${lit(n) ? '' : ' dim'}${selected === id ? ' on' : ''}`}
                        onPointerDown={(e) => down(e, id)}>
                        <title>{n.name}{n.day ? ` · ${fmtDay(n.day)}` : ''}</title>
                        <Shape n={n} w={w} h={h} />
                        <text dy="0.35em" textAnchor="middle">{n.kind === 'event' ? '◆ ' : n.kind === 'group' ? '# ' : ''}{label(n)}</text>
                      </g>
                    )
                  })}
                </g>
              </svg>
              <details className="cg-key small" open={keyOpen}
                onToggle={(e) => {
                  const open = e.currentTarget.open
                  setKeyOpen(open)
                  try { localStorage.setItem(KEY_OPEN, open ? '1' : '') } catch { /* storage off */ }
                }}>
                <summary>Key</summary>
                <ul className="plain cg-legend" aria-label="What the lines mean">
                  <li>Oval: person</li><li># Square: group chat</li><li>◆ Diamond: event</li>
                  {LEGEND.map((l) => (
                    <li key={l.kind}><svg width="26" height="8" aria-hidden="true"><line x1="1" y1="4" x2="25" y2="4"
                      className={`cg-edge k-${l.kind}`} /></svg>{l.label}</li>
                  ))}
                </ul>
              </details>
              <div className="cg-zoom" role="group" aria-label="Zoom">
                <button type="button" title="Zoom in (+)" aria-label="Zoom in" onClick={() => zoomAt(W / 2, H / 2, 1.3)}>+</button>
                <button type="button" title="Zoom out (−)" aria-label="Zoom out" onClick={() => zoomAt(W / 2, H / 2, 1 / 1.3)}>−</button>
                <button type="button" title="Fit everything (0)" onClick={() => { setView(null) }}>Fit</button>
                {moved.size > 0 && <button type="button" title="Put everyone back where they were"
                  onClick={() => { setMoved(new Map()); setView(null) }}>Reset</button>}
              </div>
            </div>
          )}
          <p className="muted small">Click someone to see their links · drag people to arrange them · drag the background
            to move around · scroll, pinch, double-click or + / − to zoom · arrow keys move · 0 fits it all</p>
        </section>

        <aside className="stack cg-side">
          {sel && sel.kind === 'event' && <EventPanel n={sel} edges={edges} byId={byId} />}
          {sel && (sel.kind === 'person' || sel.kind === 'group') && (
            <Selected n={sel} data={data} edges={edges} byId={byId}
              onLink={() => setAdding(typeof sel.id === 'number' ? sel.id : null)} />
          )}
          {sel?.kind === 'me' && <YouPanel edges={edges} byId={byId} meId={key(sel.id)} />}
          {!sel && (
            <section className="card cg-hint">
              <p className="muted small">Click someone on the graph for their links, who introduced you and their events;
                click an event for who was there.</p>
            </section>
          )}
          {data.suggestions.length > 0 && (
            <section className="card">
              <Suggestions items={data.suggestions} onDone={done} oneAtATime />
            </section>
          )}
          <section className="card stack">
            <div className="section-head">
              <h2>Your circles</h2>
              {editing === null && <button onClick={() => setEditing('new')}>New circle</button>}
            </div>
            {editing !== null && (
              <CircleEditor key={editing} id={editing} contacts={contacts} onClose={() => setEditing(null)}
                onDone={(m, id) => { setEditing(null); done(m); setCircle(id === null ? null : `circle-${id}`); setSelected(null) }} />
            )}
            {data.circles.length === 0 ? <p className="muted small">Make your own with <strong>New circle</strong>. Others
              show here once people are linked as family, someone has introduced you to people, a group chat or event has
              two of your people in it, or two of them share a tag.</p> : (
              CIRCLE_KINDS.map(({ kind, title }) => {
                const list = data.circles.filter((c) => c.kind === kind)
                if (list.length === 0) return null
                return (
                  <div key={kind} className="stack cg-circle-group">
                    <h3 className="small muted">{title}</h3>
                    <ul className="plain stack">
                      {list.map((c) => (
                        <li key={c.key}>
                          <button className={`link cg-circle${circle === c.key ? ' on' : ''}`} aria-pressed={circle === c.key}
                            onClick={() => { setCircle(circle === c.key ? null : c.key); setSelected(null) }}>
                            {c.name}</button>
                          <span className="muted small"> {c.members.length} {c.members.length === 1 ? 'person' : 'people'}</span>
                          {c.circle_id !== undefined && editing === null && messaging === null && grouping === null && (
                            <>
                              <button className="link small" onClick={() => setEditing(c.circle_id!)}
                                aria-label={`Edit ${c.name}`}>Edit</button>
                              {c.members.length > 0 && (
                                <button className="link small" onClick={() => setMessaging(c.circle_id!)}
                                  aria-label={`Message everyone in ${c.name}`}>Message</button>
                              )}
                              {c.members.length > 1 && (
                                <button className="link small" onClick={() => setGrouping(c.circle_id!)}
                                  aria-label={`A group chat with ${c.name}`}>Group chat</button>
                              )}
                            </>
                          )}
                          {c.circle_id !== undefined && messaging === c.circle_id && (
                            <CircleMessage circleId={c.circle_id} name={c.name} count={c.members.length}
                              example={byId.get(String(c.members[0]))?.name ?? ''}
                              onClose={() => setMessaging(null)}
                              onDone={(m) => { setMessaging(null); done(m) }} />
                          )}
                          {c.circle_id !== undefined && grouping === c.circle_id && (
                            <StartGroup circleId={c.circle_id} onClose={() => setGrouping(null)} />
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                )
              })
            )}
            {(data.most_connected || data.connector) && (
              <p className="small">
                {data.most_connected && <>Most connected: <Link to={`/contacts/${data.most_connected.id}?tab=people`}>
                  {data.most_connected.name}</Link> ({data.most_connected.links}). </>}
                {data.connector && <>Connector: <Link to={`/contacts/${data.connector.id}?tab=people`}>
                  {data.connector.name}</Link>, who introduced you to {data.connector.introduced}.</>}
              </p>
            )}
          </section>
          <p className="muted small">Stays on this Mac, encrypted like the rest of Carmen. Never in your texts, the digest,
            the menu bar or exports.</p>
        </aside>
      </div>
    </main>
  )
}

/** The same note to everyone in one of your circles: a draft each, to approve in Drafts. */
function CircleMessage({ circleId, name, count, example, onClose, onDone }: {
  circleId: number; name: string; count: number; example: string; onClose: () => void; onDone: (m: string) => void
}) {
  const [body, setBody] = useState('')
  const [sendOn, setSendOn] = useState(todayIso)
  const [sendAt, setSendAt] = useState('')
  const act = useAction()

  async function save(e: FormEvent) {
    e.preventDefault()
    const r = await act.run(() => post<{ drafted: number }>(`/circles/${circleId}/message`,
      { body, send_on: sendOn, send_at: sendAt || null }))
    if (r) onDone(`Drafted ${r.drafted} message${r.drafted === 1 ? '' : 's'} for ${name}: approve each one in Drafts.`)
  }

  return (
    <form className="stack cg-circle-message" onSubmit={save}>
      <label htmlFor={`cm-${circleId}`} className="small">Message everyone in {name}</label>
      <textarea id={`cm-${circleId}`} rows={3} value={body} disabled={act.busy} required
        placeholder="Dinner on Friday, {first}?" onChange={(e) => setBody(e.target.value)} />
      <p className="muted small">{'{first}'}, {'{last}'}, {'{name}'} and {'{circle}'} are filled in for each person.
        Each of the {count} gets their own draft; nothing goes until you approve it.</p>
      {body.trim() && example && (
        <p className="small cg-circle-preview"><span className="muted">For {example}: </span>{fillCircle(body.trim(), example, name)}</p>
      )}
      <div className="filters">
        <div className="field">
          <label htmlFor={`cm-on-${circleId}`}>Send on</label>
          <input id={`cm-on-${circleId}`} type="date" min={todayIso()} value={sendOn} disabled={act.busy}
            onChange={(e) => setSendOn(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={`cm-at-${circleId}`} title="Empty: with the daily run">At (optional)</label>
          <input id={`cm-at-${circleId}`} type="time" value={sendAt} disabled={act.busy}
            onChange={(e) => setSendAt(e.target.value)} />
        </div>
      </div>
      {act.error && <p className="error">{act.error}</p>}
      <div className="actions small">
        <button className="primary" disabled={act.busy || !body.trim()}>Draft {count} message{count === 1 ? '' : 's'}</button>
        <button type="button" className="link" onClick={onClose}>Cancel</button>
      </div>
    </form>
  )
}

/** Make a circle or change one: its name and who's in it (or delete it). */
function CircleEditor({ id, contacts, onClose, onDone }: {
  id: number | 'new'; contacts: Contact[]; onClose: () => void; onDone: (m: string, id: number | null) => void
}) {
  const [name, setName] = useState('')
  const [was, setWas] = useState<NamedCircle | null>(null)
  const [who, setWho] = useState<{ id: number; name: string; archived?: boolean }[]>([])
  const [loading, setLoading] = useState(id !== 'new')
  const act = useAction()

  useEffect(() => {
    if (id === 'new') return
    get<NamedCircle[]>('/circles').then((all) => {
      const c = all.find((x) => x.id === id) ?? null
      setWas(c); setName(c?.name ?? ''); setWho(c?.members ?? []); setLoading(false)
    }).catch(() => setLoading(false))
  }, [id])

  async function save(e: FormEvent) {
    e.preventDefault()
    const ids = who.map((p) => p.id)
    if (id === 'new') {
      const r = await act.run(() => post<{ id: number }>('/circles', { name, contact_ids: ids }))
      if (r) onDone(`Made ${name.trim()}.`, r.id)
      return
    }
    const before = new Set(was?.members.map((p) => p.id) ?? [])
    const added = ids.filter((i) => !before.has(i))
    const gone = [...before].filter((i) => !ids.includes(i))
    const r = await act.run(async () => {
      if (name.trim() !== was?.name) await patch(`/circles/${id}`, { name })
      if (added.length) await post(`/circles/${id}/people`, { contact_ids: added })
      if (gone.length) await post(`/circles/${id}/people/remove`, { contact_ids: gone })
      return true
    })
    if (r) onDone('Saved.', id)
  }

  async function remove() {
    if (id === 'new' || !window.confirm(`Delete ${was?.name ?? 'this circle'}? Its people stay as they are.`)) return
    if (await act.run(() => del(`/circles/${id}`))) onDone('Deleted.', null)
  }

  if (loading) return <p className="muted small">Loading…</p>
  return (
    <form className="stack edit-box" onSubmit={save}>
      <div className="field">
        <label htmlFor="circle-name">Name</label>
        <input id="circle-name" value={name} maxLength={60} required autoFocus placeholder="Uni friends"
          onChange={(e) => setName(e.target.value)} />
      </div>
      <PersonSelect label="Add someone" value={null}
        options={personOptions(contacts, { without: who.map((p) => p.id) })}
        onChange={(pid) => {
          const c = contacts.find((x) => x.id === pid)
          if (c) setWho([...who, { id: c.id, name: c.name }].sort((a, b) => a.name.localeCompare(b.name)))
        }} />
      {who.length > 0 ? (
        <ul className="plain chips" aria-label="In this circle">
          {who.map((p) => (
            <li key={p.id} className="chip">
              {p.name}{p.archived && <span className="muted small">archived</span>}
              <button type="button" className="link" aria-label={`Take ${p.name} out`}
                onClick={() => setWho(who.filter((x) => x.id !== p.id))}>×</button>
            </li>
          ))}
        </ul>
      ) : <p className="muted small">Nobody in it yet.</p>}
      {act.error && <p className="error">{act.error}</p>}
      <div className="actions">
        <button className="primary" disabled={act.busy || !name.trim()}>{id === 'new' ? 'Make circle' : 'Save'}</button>
        <button type="button" onClick={onClose}>Cancel</button>
        {id !== 'new' && <button type="button" className="link danger-link" disabled={act.busy} onClick={remove}>Delete circle</button>}
      </div>
    </form>
  )
}

/** A soft rounded area behind a circle's people (a family, or the circle you clicked),
 *  with its name above. */
function Hull({ points, label, on }: { points: Pos[]; label: string; on: boolean }) {
  if (points.length === 0) return null
  const ring = convexHull(points)
  const d = ring.length === 1
    ? `M ${ring[0].x} ${ring[0].y} l 0.01 0`
    : `M ${ring.map((p) => `${p.x} ${p.y}`).join(' L ')} Z`
  const top = Math.min(...points.map((p) => p.y))
  const mid = points.reduce((s, p) => s + p.x, 0) / points.length
  return (
    <g className={`cg-hull${on ? ' on' : ''}`} aria-hidden="true">
      <path d={d} className="cg-hull-shape" />
      <text x={mid} y={top - HULL_PAD - 6} textAnchor="middle" className="cg-hull-label">{label}</text>
    </g>
  )
}

const HULL_PAD = 46

/** The points on the outside, in order (Andrew's monotone chain). */
function convexHull(points: Pos[]): Pos[] {
  const ps = [...new Map(points.map((p) => [`${p.x},${p.y}`, p])).values()].sort((a, b) => a.x - b.x || a.y - b.y)
  if (ps.length < 3) return ps
  const cross = (o: Pos, a: Pos, b: Pos) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)
  const half = (list: Pos[]) => {
    const out: Pos[] = []
    for (const p of list) {
      while (out.length >= 2 && cross(out[out.length - 2], out[out.length - 1], p) <= 0) out.pop()
      out.push(p)
    }
    out.pop()
    return out
  }
  return [...half(ps), ...half([...ps].reverse())]
}

function Edge({ e, at, sizes, dim }: {
  e: GraphEdge; at: (id: string) => Pos; sizes: Map<string, Size>; dim: boolean
}) {
  const a = at(key(e.a))
  const b = at(key(e.b))
  let x2 = b.x
  let y2 = b.y
  if (e.kind === 'met') {                // stop the arrow at the edge of their oval
    const s = sizes.get(key(e.b)) ?? { w: 20, h: 20 }
    const dx = b.x - a.x
    const dy = b.y - a.y
    const t = Math.min(1 / Math.max(Math.hypot(dx / (s.w / 2 + 3), dy / (s.h / 2 + 3)), 0.01), 1)
    x2 = b.x - dx * t
    y2 = b.y - dy * t
  }
  const event = e.event ? ` at ${e.event.name}` : ''
  return (
    <line x1={a.x} y1={a.y} x2={x2} y2={y2} className={`cg-edge k-${e.kind}${dim ? ' dim' : ''}`}
      markerEnd={e.kind === 'met' ? 'url(#cg-arrow)' : undefined}>
      <title>{e.word}{event}{e.note ? `: ${e.note}` : ''}</title>
    </line>
  )
}

function YouPanel({ edges, byId, meId }: { edges: GraphEdge[]; byId: Map<string, GraphNode>; meId: string }) {
  const mine = edges.filter((e) => !['you', 'met', 'member', 'at'].includes(e.kind) && (key(e.a) === meId || key(e.b) === meId))
  const direct = edges.filter((e) => e.kind === 'you').length
  return (
    <section className="card stack">
      <h2>You</h2>
      {mine.length > 0 ? (
        <div className="small">
          <span className="muted">You and</span>
          <ul className="plain">{mine.map((e) => {
            const other = key(e.a) === meId ? e.b : e.a
            return <li key={key(other)}>{byId.get(key(other))?.name} · {e.word}{e.note ? ` · ${e.note}` : ''}</li>
          })}</ul>
        </div>
      ) : <p className="muted small">You haven’t linked yourself to anyone yet: on someone’s page, People &amp; gifts,
        pick <strong>You</strong> under Who.</p>}
      {direct > 0 && <p className="muted small">{direct} more you know directly (faint lines): nobody introduced you, and
        you haven’t said how you know them.</p>}
      {/^\d+$/.test(meId) && <Link to={`/contacts/${meId}?tab=people`} className="button-link">Your connections</Link>}
    </section>
  )
}

function EventPanel({ n, edges, byId }: { n: GraphNode; edges: GraphEdge[]; byId: Map<string, GraphNode> }) {
  const id = key(n.id)
  const there = edges.filter((e) => e.kind === 'at' && key(e.a) === id).map((e) => byId.get(key(e.b))).filter(Boolean) as GraphNode[]
  const eventId = Number(id.slice(1))
  const metHere = edges.filter((e) => e.kind === 'met' && e.event?.id === eventId)
  return (
    <section className="card stack">
      <div>
        <h2>{n.name}</h2>
        <p className="muted small">Event{n.day ? ` · ${fmtDay(n.day)}` : ''}</p>
      </div>
      {metHere.length > 0 && (
        <div className="small">
          <span className="muted">You met here</span>
          <ul className="plain">{metHere.map((e) => <li key={key(e.b)}>{byId.get(key(e.b))?.name}, through {byId.get(key(e.a))?.name}</li>)}</ul>
        </div>
      )}
      <div className="small">
        <span className="muted">Of your people, there</span>
        <ul className="plain">{there.map((p) => <li key={key(p.id)}>{p.name}</li>)}</ul>
      </div>
      <div className="actions"><Link to={`/events/${eventId}`} className="button-link">Open the event</Link></div>
    </section>
  )
}

function Selected({ n, data, edges, byId, onLink }: {
  n: GraphNode; data: ConnectionsGraph; edges: GraphEdge[]; byId: Map<string, GraphNode>; onLink: () => void
}) {
  const id = key(n.id)
  const introduced = edges.filter((e) => e.kind === 'met' && key(e.a) === id)
  const by = edges.find((e) => e.kind === 'met' && key(e.b) === id)
  const links = edges.filter((e) => !['met', 'you', 'member', 'at'].includes(e.kind) && (key(e.a) === id || key(e.b) === id))
  const events = edges.filter((e) => e.kind === 'at' && key(e.b) === id).map((e) => byId.get(key(e.a))).filter(Boolean) as GraphNode[]
  const name = (x: number | string) => byId.get(key(x))?.name ?? '?'
  const first = n.name.split(' ')[0]
  const circles = data.circles.filter((c) => c.kind !== 'event' && c.members.includes(n.id as number))
  return (
    <section className="card stack">
      <div>
        <div className="cg-selected-head">
          {typeof n.id === 'number' && <Avatar id={n.id} name={n.name} photoId={n.photo_id}
            kind={n.kind === 'group' ? 'group' : 'person'} size={48} />}
          <h2>{n.name} <span className="id-chip">#{n.id}</span></h2>
        </div>
        {n.about && <p className="muted small">{n.about}</p>}
        {n.tags.length > 0 && <p className="small">{n.tags.map((t) => <span key={t} className="badge">{t}</span>)}</p>}
      </div>
      {n.kind === 'group' ? (
        <p className="small">{n.links} of your people are in this group chat.</p>
      ) : (
        <>
          <div className="cg-stats">
            <div><strong>{n.introduced}</strong><span className="muted small">introduced</span></div>
            <div><strong>{links.length}</strong><span className="muted small">links</span></div>
          </div>
          {by && (
            <p className="small">You met {first} through <strong>{name(by.a)}</strong>
              {by.event && <> at <Link to={`/events/${by.event.id}`}>{by.event.name}</Link> ({fmtDay(by.event.day)})</>}
              {by.note ? ` · ${by.note}` : ''}</p>
          )}
          {introduced.length > 0 && (
            <div className="small">
              <span className="muted">Introduced you to</span>
              <ul className="plain">{introduced.map((e) => <li key={key(e.b)}>{name(e.b)}
                {e.event ? ` at ${e.event.name}` : ''}{e.note ? ` · ${e.note}` : ''}</li>)}</ul>
            </div>
          )}
          {links.length > 0 && (
            <div className="small">
              <span className="muted">Knows</span>
              <ul className="plain">{links.map((e) => {
                const other = key(e.a) === id ? e.b : e.a
                return <li key={key(other)}>{name(other)} · {e.word}{e.note ? ` · ${e.note}` : ''}</li>
              })}</ul>
            </div>
          )}
          {events.length > 0 && (
            <p className="small"><span className="muted">At </span>
              {events.map((ev, i) => <span key={key(ev.id)}>{i ? ', ' : ''}
                <Link to={`/events/${key(ev.id).slice(1)}`}>{ev.name}</Link></span>)}</p>
          )}
          {circles.length > 0 && <p className="small muted">In {circles.map((c) => c.name).join(', ')}</p>}
        </>
      )}
      <div className="actions">
        <Link to={`/contacts/${n.id}?tab=${n.kind === 'group' ? 'overview' : 'connections'}`} className="button-link">
          Open {first}’s page</Link>
        {n.kind === 'person' && <button onClick={onLink}>Link {first} to someone</button>}
      </div>
    </section>
  )
}

function AddLink({ contacts, from, onDone }: { contacts: Contact[]; from: number | null; onDone: (m: string) => void }) {
  const [a, setA] = useState<number | null>(from)
  const [b, setB] = useState<number | null>(null)
  const [how, setHow] = useState<'met' | LinkKind>('friends')
  const [note, setNote] = useState('')
  const act = useAction()
  const me = contacts.find((c) => c.is_me)
  const youIn = me !== undefined && (a === me.id || b === me.id)
  const kind = youIn && how === 'met' ? 'friends' : how

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (a === null || b === null) return
    const r = await act.run(() => kind === 'met'
      ? put(`/contacts/${b}/met-through`, { through_id: a, note: note || null })
      : post('/connections', { a, b, kind, note: note || null }))
    if (r) onDone('Saved.')
  }

  return (
    <form className="card stack" onSubmit={submit}>
      <div className="cg-add">
        <PersonSelect label="Someone" value={a} onChange={setA}
          options={personOptions(contacts, { withMe: true, without: b === null ? [] : [b] })} />
        <div className="field">
          <label htmlFor="cg-how">How</label>
          <select id="cg-how" value={kind} onChange={(e) => setHow(e.target.value as typeof how)}>
            {LINK_KINDS.filter((k) => k.key !== 'other').map((k) => <option key={k.key} value={k.key}>{PHRASES[k.key]}</option>)}
            {!youIn && <option value="met">introduced you to (met through)</option>}
            <option value="other">{PHRASES.other}</option>
          </select>
        </div>
        <PersonSelect label="Someone else" value={b} onChange={setB}
          options={personOptions(contacts, { withMe: true, without: a === null ? [] : [a] })} />
      </div>
      <div className="field">
        <label htmlFor="cg-note">{kind === 'met' ? 'Where or when (optional)' : 'Note (optional)'}</label>
        <input id="cg-note" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)}
          placeholder={kind === 'met' ? '2021, Jo’s birthday' : youIn ? 'best friends' : 'same team at work'} />
      </div>
      {act.error && <p className="error">{act.error}</p>}
      <div className="actions">
        <button className="primary" disabled={act.busy || a === null || b === null}>Add</button>
      </div>
    </form>
  )
}
