import React, { useEffect, useState } from 'react'
import { UserPlus, ShieldCheck, ShieldAlert } from 'lucide-react'
import { api } from '../api'
import { Card, Badge, Modal, Field, Err, fmt } from '../components/ui'

export default function Admin() {
  const [users, setUsers] = useState([]), [logs, setLogs] = useState([]), [chain, setChain] = useState(null)
  const [open, setOpen] = useState(false), [err, setErr] = useState(''), [f, setF] = useState({ name: '', email: '', password: '', role: 'investigator' })
  const load = () => { api.users().then(setUsers); api.audit().then(setLogs); api.auditVerify().then(setChain) }
  useEffect(() => { load() }, [])
  const add = async () => { setErr(''); try { await api.createUser(f); setOpen(false); setF({ name: '', email: '', password: '', role: 'investigator' }); load() } catch (e) { setErr(e.message) } }
  const toggle = async (u) => { try { await api.patchUser(u.id, { status: u.status === 'active' ? 'disabled' : 'active' }); load() } catch (e) { alert(e.message) } }
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between"><div><h1 className="text-2xl font-semibold">Administration</h1><p className="text-sm text-slate-400">Users, roles and the tamper-evident audit trail</p></div>
        <button className="btn-primary" onClick={() => setOpen(true)}><UserPlus size={16} />New user</button></div>
      <Card className="p-0 overflow-hidden"><table className="w-full"><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Created</th><th /></tr></thead>
        <tbody>{users.map((u) => <tr key={u.id}><td>{u.name}</td><td className="text-slate-400">{u.email}</td><td><Badge>{u.role}</Badge></td><td><Badge>{u.status}</Badge></td><td className="text-xs text-slate-400">{fmt(u.created_at)}</td>
          <td><button className="btn-ghost !py-1" onClick={() => toggle(u)}>{u.status === 'active' ? 'Disable' : 'Enable'}</button></td></tr>)}</tbody></table></Card>
      <Card className="p-0 overflow-hidden">
        <div className="flex items-center justify-between p-4"><h3 className="font-medium">Audit log</h3>
          {chain && <span className={`text-xs flex items-center gap-1 ${chain.valid ? 'text-emerald-300' : 'text-rose-300'}`}>{chain.valid ? <ShieldCheck size={14} /> : <ShieldAlert size={14} />}{chain.valid ? `Hash chain intact (${chain.entries} entries)` : `Chain broken at entry ${chain.broken_at_entry}`}</span>}</div>
        <div className="max-h-[480px] overflow-auto"><table className="w-full"><thead><tr><th>Time</th><th>User</th><th>Action</th><th>Resource</th><th>Result</th></tr></thead>
          <tbody>{logs.map((l) => <tr key={l.id}><td className="text-xs text-slate-400 whitespace-nowrap">{fmt(l.timestamp)}</td><td className="text-xs">{l.user}</td><td className="font-mono text-xs">{l.action}</td><td className="text-xs text-slate-400">{l.resource}</td><td><Badge>{l.result}</Badge></td></tr>)}</tbody></table></div>
      </Card>
      {open && <Modal title="Create user" onClose={() => setOpen(false)}><Err e={err} />
        <Field label="Name"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Email"><input className="input" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label="Password (8+ chars, letters + digits)"><input type="password" className="input" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
        <Field label="Role"><select className="input" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="investigator">Investigator</option><option value="admin">Administrator</option></select></Field>
        <button className="btn-primary w-full justify-center" onClick={add}>Create user</button></Modal>}
    </div>
  )
}
