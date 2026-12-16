import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { api } from '../api'
import { Card, Badge, Modal, Field, Err, Empty, fmt } from '../components/ui'

export default function Cases() {
  const [rows, setRows] = useState(null), [open, setOpen] = useState(false), [err, setErr] = useState('')
  const [f, setF] = useState({ case_number: '', title: '', description: '', incident_start: '', incident_end: '' })
  const load = () => api.cases().then(setRows)
  useEffect(() => { load() }, [])
  const save = async () => {
    setErr('')
    try {
      const b = { ...f }; ['incident_start', 'incident_end'].forEach((k) => { b[k] = b[k] ? b[k] + ':00' : null })
      await api.createCase(b); setOpen(false); setF({ case_number: '', title: '', description: '', incident_start: '', incident_end: '' }); load()
    } catch (e) { setErr(e.message) }
  }
  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div><h1 className="text-2xl font-semibold">Cases</h1><p className="text-sm text-slate-400">Case-centric investigation workspaces</p></div>
        <button className="btn-primary" onClick={() => setOpen(true)}><Plus size={16} />New case</button>
      </div>
      <Card className="p-0 overflow-hidden">
        {!rows ? <Empty>Loading…</Empty> : !rows.length ? <Empty>No cases yet. Create one, e.g. MF-2026-001.</Empty> :
          <table className="w-full"><thead><tr><th>Case</th><th>Title</th><th>Status</th><th>Evidence</th><th>Artifacts</th><th>Findings</th><th>Created</th></tr></thead>
            <tbody>{rows.map((c) => <tr key={c.id}>
              <td className="font-mono text-xs"><Link className="text-cyan-300 hover:underline" to={`/cases/${c.id}`}>{c.case_number}</Link></td>
              <td>{c.title}</td><td><Badge>{c.status}</Badge></td><td>{c.evidence_count}</td><td>{c.artifact_count}</td><td>{c.finding_count}</td><td className="text-slate-400 text-xs">{fmt(c.created_at)}</td></tr>)}</tbody></table>}
      </Card>
      {open && <Modal title="Create case" onClose={() => setOpen(false)}>
        <Err e={err} />
        <Field label="Case number"><input className="input" value={f.case_number} onChange={(e) => setF({ ...f, case_number: e.target.value })} placeholder="MF-2026-001" /></Field>
        <Field label="Title"><input className="input" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="Suspected data leak — synthetic device" /></Field>
        <Field label="Description"><textarea className="input h-24" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Incident start (UTC)"><input type="datetime-local" className="input" value={f.incident_start} onChange={(e) => setF({ ...f, incident_start: e.target.value })} /></Field>
          <Field label="Incident end (UTC)"><input type="datetime-local" className="input" value={f.incident_end} onChange={(e) => setF({ ...f, incident_end: e.target.value })} /></Field>
        </div>
        <button className="btn-primary w-full justify-center" onClick={save} disabled={!f.case_number || !f.title}>Create case</button>
      </Modal>}
    </div>
  )
}
