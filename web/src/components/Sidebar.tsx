import { NavLink } from 'react-router'
import { NAV, type Counts, type NavItem } from '../nav.ts'
import type { SendStatus } from '../types.ts'
import StatusPills from './StatusPills.tsx'

const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)

/** A number beside a menu item; nothing when it's 0. Drafts stand out: they wait on you. */
export function CountBadge({ item, counts }: { item: NavItem; counts: Counts }) {
  const n = item.count ? counts[item.count] ?? 0 : 0
  if (!n) return null
  return (
    <span className={`nav-count${item.count === 'drafts' ? ' strong' : ''}`}
      aria-label={`${n} ${item.count === 'drafts' ? 'to review' : 'due'}`}>{n > 99 ? '99+' : n}</span>
  )
}

/** The menu down the left on a computer (a phone gets the tab bar instead). */
export default function Sidebar({ counts, status, onFind, onLogout }: {
  counts: Counts; status: SendStatus; onFind: () => void; onLogout: () => void
}) {
  return (
    <aside className="sidebar">
      <div className="brand-row">
        <span className="brand-mark" aria-hidden="true">C</span>
        <span className="brand">Carmen</span>
      </div>
      <button className="find-btn" onClick={onFind}>
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" />
        </svg>
        <span>Find someone…</span>
        <kbd>{isMac ? '⌘K' : 'Ctrl K'}</kbd>
      </button>
      <nav aria-label="Pages" className="side-nav">
        {NAV.map((g) => (
          <div key={g.title ?? 'top'} className="side-group">
            {g.title && <h2>{g.title}</h2>}
            {g.items.map((it) => (
              <NavLink key={it.to} to={it.to} className="side-link">
                <span>{it.label}</span>
                <CountBadge item={it} counts={counts} />
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="side-foot">
        <StatusPills status={status} />
        <NavLink to="/settings" className="side-link">Settings</NavLink>
        <NavLink to="/help" className="side-link">Help</NavLink>
        <button className="side-link" onClick={onLogout}>Log out</button>
      </div>
    </aside>
  )
}
