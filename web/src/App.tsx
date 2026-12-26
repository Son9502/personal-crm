import { useCallback, useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router'
import { del, get, patch, post, setUnauthorizedHandler } from './api.ts'
import FindPerson from './components/FindPerson.tsx'
import Sidebar from './components/Sidebar.tsx'
import StatusPills from './components/StatusPills.tsx'
import TabBar from './components/TabBar.tsx'
import type { Counts } from './nav.ts'
import Ask from './pages/Ask.tsx'
import Calendar from './pages/Calendar.tsx'
import EventPage from './pages/Event.tsx'
import Events from './pages/Events.tsx'
import ImportCalendar from './pages/ImportCalendar.tsx'
import Contact from './pages/Contact.tsx'
import Connections from './pages/Connections.tsx'
import Contacts from './pages/Contacts.tsx'
import Drafts from './pages/Drafts.tsx'
import Duplicates from './pages/Duplicates.tsx'
import Help from './pages/Help.tsx'
import Settings from './pages/Settings.tsx'
import Holiday from './pages/Holiday.tsx'
import Holidays from './pages/Holidays.tsx'
import ImportContacts from './pages/ImportContacts.tsx'
import Login from './pages/Login.tsx'
import More from './pages/More.tsx'
import ReachOut from './pages/ReachOut.tsx'
import Suggestions from './pages/Suggestions.tsx'
import Report from './pages/Report.tsx'
import Tag from './pages/Tag.tsx'
import Tags from './pages/Tags.tsx'
import Today from './pages/Today.tsx'
import { applyPrefs, type Prefs, type PrefsInfo } from './prefs.ts'
import { PrefsContext } from './prefsContext.ts'
import { StatusContext } from './status.ts'
import type { SendStatus } from './types.ts'

type Auth = 'checking' | 'in' | 'out'

export default function App() {
  const [auth, setAuth] = useState<Auth>('checking')
  const [status, setStatus] = useState<SendStatus>({ paused: false, dry_run: false })
  const [prefsInfo, setPrefsInfo] = useState<PrefsInfo | null>(null)
  const [counts, setCounts] = useState<Counts>({})
  const [finding, setFinding] = useState(false)
  const { pathname } = useLocation()

  const applyInfo = useCallback((info: PrefsInfo) => {
    applyPrefs(info.values)
    setPrefsInfo(info)  // redraws everything, so dates and lists follow the new settings
  }, [])
  const savePrefs = useCallback(async (changes: Partial<Prefs>) => {
    applyInfo(await patch<PrefsInfo>('/preferences', changes))
  }, [applyInfo])
  const resetPrefs = useCallback(async () => {
    applyInfo(await post<PrefsInfo>('/preferences/reset', {}))
  }, [applyInfo])

  useEffect(() => {
    setUnauthorizedHandler(() => setAuth('out'))
    get<{ logged_in: boolean }>('/session')
      .then((s) => setAuth(s.logged_in ? 'in' : 'out'))
      .catch(() => setAuth('out'))
  }, [])

  useEffect(() => {
    if (auth !== 'in') return
    get<SendStatus>('/status').then(setStatus).catch(() => {})
    get<PrefsInfo>('/preferences').then(applyInfo).catch(() => {})
  }, [auth, applyInfo])

  // The menu's numbers: fresh on every page change, and every minute while open.
  useEffect(() => {
    if (auth !== 'in') return
    const load = () => { get<Counts>('/counts').then(setCounts).catch(() => {}) }
    load()
    const timer = window.setInterval(load, 60_000)
    return () => window.clearInterval(timer)
  }, [auth, pathname])

  // ⌘K / Ctrl K opens Find someone from anywhere.
  useEffect(() => {
    if (auth !== 'in') return
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setFinding(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [auth])

  if (auth === 'checking') return <main className="page"><p className="muted">Loading…</p></main>
  if (auth === 'out') return <Login onLogin={() => setAuth('in')} />

  async function logout() {
    await del('/session').catch(() => {})
    setAuth('out')
  }

  return (
    <PrefsContext.Provider value={{ info: prefsInfo, save: savePrefs, reset: resetPrefs }}>
    <StatusContext.Provider value={status}>
      <div className="shell">
      <Sidebar counts={counts} status={status} onFind={() => setFinding(true)} onLogout={logout} />
      <div className="shell-main">
      <header className="mobile-top">
        <span className="brand-mark" aria-hidden="true">C</span>
        <span className="brand">Carmen</span>
        <StatusPills status={status} />
        <button className="find-icon" aria-label="Find someone" onClick={() => setFinding(true)}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" />
          </svg>
        </button>
      </header>
      <Routes>
        <Route path="/" element={<Navigate to="/today" replace />} />
        <Route path="/today" element={<Today />} />
        <Route path="/drafts" element={<Drafts />} />
        <Route path="/contacts" element={<Contacts />} />
        <Route path="/contacts/import" element={<ImportContacts />} />
        <Route path="/contacts/duplicates" element={<Duplicates />} />
        <Route path="/contacts/:id" element={<Contact />} />
        <Route path="/holidays" element={<Holidays />} />
        <Route path="/holidays/:id" element={<Holiday />} />
        <Route path="/tags" element={<Tags />} />
        <Route path="/tags/:name" element={<Tag />} />
        <Route path="/report" element={<Report />} />
        <Route path="/ask" element={<Ask />} />
        <Route path="/reach-out" element={<ReachOut />} />
        <Route path="/suggestions" element={<Suggestions />} />
        <Route path="/calendar" element={<Calendar />} />
        <Route path="/connections" element={<Connections />} />
        <Route path="/events" element={<Events />} />
        <Route path="/events/import" element={<ImportCalendar />} />
        <Route path="/events/:id" element={<EventPage />} />
        <Route path="/help" element={<Help />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/more" element={<More counts={counts} onLogout={logout} />} />
        <Route path="*" element={<main className="page"><h1>Not found</h1></main>} />
      </Routes>
      </div>
      <TabBar counts={counts} />
      </div>
      <FindPerson open={finding} onClose={() => setFinding(false)} />
    </StatusContext.Provider>
    </PrefsContext.Provider>
  )
}
