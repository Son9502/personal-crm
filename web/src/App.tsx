import { useCallback, useEffect, useState } from 'react'
import { Navigate, NavLink, Route, Routes } from 'react-router'
import { del, get, patch, post, setUnauthorizedHandler } from './api.ts'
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

  if (auth === 'checking') return <main className="page"><p className="muted">Loading…</p></main>
  if (auth === 'out') return <Login onLogin={() => setAuth('in')} />

  async function logout() {
    await del('/session').catch(() => {})
    setAuth('out')
  }

  return (
    <PrefsContext.Provider value={{ info: prefsInfo, save: savePrefs, reset: resetPrefs }}>
    <StatusContext.Provider value={status}>
      <header className="topbar">
        <span className="brand">Carmen</span>
        <nav>
          <NavLink to="/today">Today</NavLink>
          <NavLink to="/drafts">Drafts</NavLink>
          <NavLink to="/reach-out">Reach out</NavLink>
          <NavLink to="/calendar">Calendar</NavLink>
          <NavLink to="/events">Events</NavLink>
          <NavLink to="/contacts">Contacts</NavLink>
          <NavLink to="/connections">Connections</NavLink>
          <NavLink to="/holidays">Holidays</NavLink>
          <NavLink to="/tags">Tags</NavLink>
          <NavLink to="/report">Report</NavLink>
        </nav>
        {status.paused && <span className="pill warn" title="CRM_PAUSE=1 in .env">Sending paused</span>}
        {status.demo && (
          <span className="pill" title="crm demo: made-up people; nothing is sent, nothing of yours is read">Demo</span>
        )}
        {status.dry_run && !status.paused && !status.demo && (
          <span className="pill" title="CRM_DRY_RUN=1: messages are only printed">Dry run</span>
        )}
        <NavLink to="/settings" className="help-link">Settings</NavLink>
        <NavLink to="/help" className="help-link">Help</NavLink>
        <button className="link" onClick={logout}>Log out</button>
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
        <Route path="/reach-out" element={<ReachOut />} />
        <Route path="/suggestions" element={<Suggestions />} />
        <Route path="/calendar" element={<Calendar />} />
        <Route path="/connections" element={<Connections />} />
        <Route path="/events" element={<Events />} />
        <Route path="/events/import" element={<ImportCalendar />} />
        <Route path="/events/:id" element={<EventPage />} />
        <Route path="/help" element={<Help />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<main className="page"><h1>Not found</h1></main>} />
      </Routes>
    </StatusContext.Provider>
    </PrefsContext.Provider>
  )
}
