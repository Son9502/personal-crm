import { useEffect, useState } from 'react'
import { Navigate, NavLink, Route, Routes } from 'react-router'
import { del, get, setUnauthorizedHandler } from './api.ts'
import Contact from './pages/Contact.tsx'
import Contacts from './pages/Contacts.tsx'
import Drafts from './pages/Drafts.tsx'
import Help from './pages/Help.tsx'
import Holiday from './pages/Holiday.tsx'
import Holidays from './pages/Holidays.tsx'
import ImportContacts from './pages/ImportContacts.tsx'
import Login from './pages/Login.tsx'
import ReachOut from './pages/ReachOut.tsx'
import Report from './pages/Report.tsx'
import Tag from './pages/Tag.tsx'
import Tags from './pages/Tags.tsx'
import { StatusContext } from './status.ts'
import type { SendStatus } from './types.ts'

type Auth = 'checking' | 'in' | 'out'

export default function App() {
  const [auth, setAuth] = useState<Auth>('checking')
  const [status, setStatus] = useState<SendStatus>({ paused: false, dry_run: false })

  useEffect(() => {
    setUnauthorizedHandler(() => setAuth('out'))
    get<{ logged_in: boolean }>('/session')
      .then((s) => setAuth(s.logged_in ? 'in' : 'out'))
      .catch(() => setAuth('out'))
  }, [])

  useEffect(() => {
    if (auth === 'in') get<SendStatus>('/status').then(setStatus).catch(() => {})
  }, [auth])

  if (auth === 'checking') return <main className="page"><p className="muted">Loading…</p></main>
  if (auth === 'out') return <Login onLogin={() => setAuth('in')} />

  async function logout() {
    await del('/session').catch(() => {})
    setAuth('out')
  }

  return (
    <StatusContext.Provider value={status}>
      <header className="topbar">
        <span className="brand">personal-crm</span>
        <nav>
          <NavLink to="/drafts">Drafts</NavLink>
          <NavLink to="/reach-out">Reach out</NavLink>
          <NavLink to="/contacts">Contacts</NavLink>
          <NavLink to="/holidays">Holidays</NavLink>
          <NavLink to="/tags">Tags</NavLink>
          <NavLink to="/report">Report</NavLink>
        </nav>
        {status.paused && <span className="pill warn" title="CRM_PAUSE=1 in .env">Sending paused</span>}
        {status.dry_run && !status.paused && (
          <span className="pill" title="CRM_DRY_RUN=1: messages are only printed">Dry run</span>
        )}
        <NavLink to="/help" className="help-link">Help</NavLink>
        <button className="link" onClick={logout}>Log out</button>
      </header>
      <Routes>
        <Route path="/" element={<Navigate to="/drafts" replace />} />
        <Route path="/drafts" element={<Drafts />} />
        <Route path="/contacts" element={<Contacts />} />
        <Route path="/contacts/import" element={<ImportContacts />} />
        <Route path="/contacts/:id" element={<Contact />} />
        <Route path="/holidays" element={<Holidays />} />
        <Route path="/holidays/:id" element={<Holiday />} />
        <Route path="/tags" element={<Tags />} />
        <Route path="/tags/:name" element={<Tag />} />
        <Route path="/report" element={<Report />} />
        <Route path="/reach-out" element={<ReachOut />} />
        <Route path="/help" element={<Help />} />
        <Route path="*" element={<main className="page"><h1>Not found</h1></main>} />
      </Routes>
    </StatusContext.Provider>
  )
}
