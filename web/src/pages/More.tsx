import { Link } from 'react-router'
import { CountBadge } from '../components/Sidebar.tsx'
import { NAV, OTHER_PAGES, TAB_PAGES, type Counts } from '../nav.ts'

/** On a phone, every page without a tab of its own, grouped as in the sidebar. */
export default function More({ counts, onLogout }: { counts: Counts; onLogout: () => void }) {
  const groups = NAV.map((g) => ({ ...g, items: g.items.filter((it) => !TAB_PAGES.includes(it.to)) }))
    .filter((g) => g.items.length > 0)
  return (
    <main className="page">
      <h1>More</h1>
      <div className="stack section-gap">
        {groups.map((g) => (
          <section key={g.title ?? 'top'} className="more-group">
            {g.title && <h2 className="more-title">{g.title}</h2>}
            <ul className="more-list">
              {g.items.map((it) => (
                <li key={it.to}><Link to={it.to}><span>{it.label}</span><CountBadge item={it} counts={counts} /></Link></li>
              ))}
            </ul>
          </section>
        ))}
        <section className="more-group">
          <ul className="more-list">
            {OTHER_PAGES.map((it) => <li key={it.to}><Link to={it.to}>{it.label}</Link></li>)}
            <li><button className="danger-quiet" onClick={onLogout}>Log out</button></li>
          </ul>
        </section>
      </div>
    </main>
  )
}
