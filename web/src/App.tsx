import { useEffect, useState } from 'react'
import { Navigate, NavLink, Route, Routes } from 'react-router'
import { del, get, setUnauthorizedHandler } from './api.ts'
import Drafts from './pages/Drafts.tsx'
import Login from './pages/Login.tsx'

type Auth = 'checking' | 'in' | 'out'

export default function App() {
  const [auth, setAuth] = useState<Auth>('checking')

  useEffect(() => {
    setUnauthorizedHandler(() => setAuth('out'))
    get<{ logged_in: boolean }>('/session')
      .then((s) => setAuth(s.logged_in ? 'in' : 'out'))
      .catch(() => setAuth('out'))
  }, [])

  if (auth === 'checking') return <main className="page"><p className="muted">Loading…</p></main>
  if (auth === 'out') return <Login onLogin={() => setAuth('in')} />

  async function logout() {
    await del('/session').catch(() => {})
    setAuth('out')
  }

  return (
    <>
      <header className="topbar">
        <span className="brand">personal-crm</span>
        <nav>
          <NavLink to="/drafts">Drafts</NavLink>
        </nav>
        <button className="link" onClick={logout}>Log out</button>
      </header>
      <Routes>
        <Route path="/" element={<Navigate to="/drafts" replace />} />
        <Route path="/drafts" element={<Drafts />} />
        <Route path="*" element={<main className="page"><h1>Not found</h1></main>} />
      </Routes>
    </>
  )
}
