import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Fingerprint, Lock } from 'lucide-react'
import { api, setSession } from '../api'
import { Err, Field } from '../components/ui'

export default function Login() {
  const [email, setEmail] = useState(''), [pw, setPw] = useState(''), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const nav = useNavigate()
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr('')
    try { const r = await api.login(email, pw); setSession(r.access_token, r.user); nav('/') }
    catch (x) { setErr(x.message) } finally { setBusy(false) }
  }
  return (
    <div className="min-h-screen grid place-items-center p-4">
      <form onSubmit={submit} className="glass p-8 w-full max-w-md">
        <div className="h-14 w-14 rounded-2xl bg-gradient-to-br from-indigo-500 to-cyan-400 grid place-items-center mb-5"><Fingerprint size={30} /></div>
        <h1 className="text-2xl font-semibold">MobileForensic</h1>
        <p className="text-sm text-slate-400 mb-6">Android digital evidence acquisition &amp; analysis platform</p>
        <Err e={err} />
        <Field label="Email"><input className="input" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="investigator@mobileforensic.local" autoFocus /></Field>
        <Field label="Password"><input className="input" type="password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
        <button className="btn-primary w-full justify-center mt-2" disabled={busy}><Lock size={15} />{busy ? 'Signing in…' : 'Sign in securely'}</button>
        <p className="text-[11px] text-slate-500 mt-5 text-center">Sessions expire automatically. All actions are audit-logged.</p>
      </form>
    </div>
  )
}
