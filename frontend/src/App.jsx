import React from 'react'
import { Routes, Route, Navigate, NavLink, useNavigate } from 'react-router-dom'
import { LayoutDashboard, Briefcase, ShieldCheck, Users, LogOut, Fingerprint } from 'lucide-react'
import { getToken, getUser, clearSession } from './api'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Cases from './pages/Cases'
import CaseDetail from './pages/CaseDetail'
import Admin from './pages/Admin'

function Layout({ children }) {
  const user = getUser(), nav = useNavigate()
  const link = ({ isActive }) => `flex items-center gap-3 px-3 py-2 rounded-xl text-sm transition ${isActive ? 'bg-gradient-to-r from-indigo-500/25 to-cyan-500/10 text-white border border-white/10' : 'text-slate-400 hover:text-white hover:bg-white/5'}`
  return (
    <div className="min-h-screen flex">
      <aside className="w-64 shrink-0 p-4 hidden md:flex flex-col border-r border-white/5 bg-black/20 backdrop-blur-xl sticky top-0 h-screen">
        <div className="flex items-center gap-3 px-2 py-3 mb-6">
          <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 grid place-items-center"><Fingerprint size={22} /></div>
          <div><div className="font-semibold leading-tight">MobileForensic</div><div className="text-[11px] text-slate-500">Android evidence platform</div></div>
        </div>
        <nav className="space-y-1">
          <NavLink to="/" end className={link}><LayoutDashboard size={17} />Dashboard</NavLink>
          <NavLink to="/cases" className={link}><Briefcase size={17} />Cases</NavLink>
          {user?.role === 'admin' && <NavLink to="/admin" className={link}><Users size={17} />Administration</NavLink>}
        </nav>
        <div className="mt-auto glass p-3">
          <div className="text-sm font-medium truncate">{user?.name}</div>
          <div className="text-xs text-slate-500 truncate mb-3">{user?.email} · {user?.role}</div>
          <button className="btn-ghost w-full justify-center" onClick={() => { clearSession(); nav('/login') }}><LogOut size={15} />Sign out</button>
        </div>
      </aside>
      <main className="flex-1 p-6 lg:p-8 max-w-[1500px] mx-auto w-full min-w-0">
        <div className="flex items-center gap-2 text-xs text-amber-300/80 bg-amber-500/5 border border-amber-500/20 rounded-xl px-3 py-2 mb-6">
          <ShieldCheck size={14} />Authorized or synthetic evidence only. Automated scores are investigative aids, not proof.
        </div>
        {children}
      </main>
    </div>
  )
}

const Private = ({ children, admin }) => {
  if (!getToken()) return <Navigate to="/login" replace />
  if (admin && getUser()?.role !== 'admin') return <Navigate to="/" replace />
  return <Layout>{children}</Layout>
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/" element={<Private><Dashboard /></Private>} />
      <Route path="/cases" element={<Private><Cases /></Private>} />
      <Route path="/cases/:id" element={<Private><CaseDetail /></Private>} />
      <Route path="/admin" element={<Private admin><Admin /></Private>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
