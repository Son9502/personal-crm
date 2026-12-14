import type { ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router'
import { TAB_PAGES, type Counts, type NavItem } from '../nav.ts'
import { CountBadge } from './Sidebar.tsx'

const icon = (d: ReactNode) => (
  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{d}</svg>
)

const TABS: (NavItem & { icon: ReactNode })[] = [
  { to: '/today', label: 'Today', icon: icon(<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z" />) },
  { to: '/drafts', label: 'Drafts', count: 'drafts', icon: icon(<path d="M4 4h16v12H8l-4 4z" />) },
  { to: '/contacts', label: 'People', icon: icon(<><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4 4-6 8-6s8 2 8 6" /></>) },
  { to: '/calendar', label: 'Calendar', icon: icon(<><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></>) },
]

/** The bar along the bottom on a phone: four main pages and More for the rest. */
export default function TabBar({ counts }: { counts: Counts }) {
  const { pathname } = useLocation()
  const onMore = !TAB_PAGES.some((p) => pathname === p || pathname.startsWith(`${p}/`))
  return (
    <nav className="tabbar" aria-label="Pages">
      {TABS.map((t) => (
        <NavLink key={t.to} to={t.to}>
          {t.icon}
          <span>{t.label}</span>
          <CountBadge item={t} counts={counts} />
        </NavLink>
      ))}
      <NavLink to="/more" className={onMore ? 'active' : undefined} aria-current={onMore ? 'page' : undefined}>
        {icon(<><circle cx="5" cy="12" r="1.5" /><circle cx="12" cy="12" r="1.5" /><circle cx="19" cy="12" r="1.5" /></>)}
        <span>More</span>
        {counts.reach_out ? <span className="nav-count dot" aria-label="Reach out has people due" /> : null}
      </NavLink>
    </nav>
  )
}
