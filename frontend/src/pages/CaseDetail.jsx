import React, { useEffect, useState, useCallback } from 'react'
import { useParams } from 'react-router-dom'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, AreaChart, Area, CartesianGrid } from 'recharts'
import { Upload, ShieldCheck, RefreshCw, History, Search, FileDown, Plus, Trash2, Link2, Users } from 'lucide-react'
import { api } from '../api'
import { Card, Badge, Risk, Modal, Field, Err, Empty, Stat, fmt, bytes } from '../components/ui'
import { COLORS } from './Dashboard'

const TABS = ['Overview', 'Evidence', 'Artifacts', 'Timeline', 'Findings', 'Report']
const TYPES = ['sms', 'call', 'contact', 'browser', 'application', 'media', 'location', 'notification', 'filesystem']
const tooltip = { contentStyle: { background: '#0b1120', border: '1px solid #334155', borderRadius: 12 } }

export default function CaseDetail() {
  const { id } = useParams()
  const [c, setC] = useState(null), [tab, setTab] = useState('Overview'), [draft, setDraft] = useState(null)
  const reload = useCallback(() => api.getCase(id).then(setC), [id])
  useEffect(() => { reload() }, [reload])
  if (!c) return <Empty>Loading…</Empty>
  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
        <div><div className="font-mono text-xs text-cyan-300">{c.case_number}</div><h1 className="text-2xl font-semibold">{c.title}</h1>
          <p className="text-sm text-slate-400 max-w-3xl">{c.description}</p>
          {c.incident_start && <p className="text-xs text-slate-500 mt-1">Incident window: {fmt(c.incident_start)} → {fmt(c.incident_end)}</p>}</div>
        <select className="input !w-auto" value={c.status} onChange={(e) => api.patchCase(id, { status: e.target.value }).then(setC)}>
          <option value="open">Open</option><option value="in_review">In review</option><option value="closed">Closed</option></select>
      </div>
      <div className="flex gap-1 mb-5 overflow-x-auto p-1 glass !rounded-xl w-fit max-w-full">
        {TABS.map((t) => <button key={t} onClick={() => setTab(t)} className={`px-4 py-1.5 rounded-lg text-sm whitespace-nowrap ${tab === t ? 'bg-gradient-to-r from-indigo-500 to-cyan-500 text-white' : 'text-slate-400 hover:text-white'}`}>{t}</button>)}
      </div>
      {tab === 'Overview' && <Overview id={id} c={c} />}
      {tab === 'Evidence' && <EvidenceTab id={id} c={c} onChange={reload} />}
      {tab === 'Artifacts' && <ArtifactsTab id={id} c={c} flag={(a) => { setDraft(a); setTab('Findings') }} />}
      {tab === 'Timeline' && <TimelineTab id={id} c={c} />}
      {tab === 'Findings' && <FindingsTab id={id} draft={draft} clear={() => setDraft(null)} onChange={reload} />}
      {tab === 'Report' && <ReportTab id={id} c={c} />}
    </div>
  )
}

function Overview({ id }) {
  const [s, setS] = useState(null), [rel, setRel] = useState([])
  useEffect(() => { api.stats(id).then(setS); api.relationships(id).then(setRel) }, [id])
  if (!s) return <Empty>Loading…</Empty>
  const types = Object.entries(s.by_type).map(([name, count]) => ({ name, count }))
  return (
    <div className="grid lg:grid-cols-2 gap-4">
      <Card><h3 className="font-medium mb-3">Artifacts by type</h3>
        {types.length ? <div className="h-64"><ResponsiveContainer><BarChart data={types}><XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }} /><YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} /><Tooltip {...tooltip} /><Bar dataKey="count" fill="#6366f1" radius={[6, 6, 0, 0]} /></BarChart></ResponsiveContainer></div> : <Empty>No artifacts processed yet.</Empty>}</Card>
      <Card><h3 className="font-medium mb-3">Activity per day (UTC)</h3>
        {s.per_day.length ? <div className="h-64"><ResponsiveContainer><AreaChart data={s.per_day}><defs><linearGradient id="g" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#22d3ee" stopOpacity={0.5} /><stop offset="100%" stopColor="#22d3ee" stopOpacity={0} /></linearGradient></defs><CartesianGrid stroke="#1e293b" /><XAxis dataKey="day" tick={{ fill: '#94a3b8', fontSize: 11 }} /><YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} /><Tooltip {...tooltip} /><Area dataKey="count" stroke="#22d3ee" fill="url(#g)" /></AreaChart></ResponsiveContainer></div> : <Empty>No dated events.</Empty>}</Card>
      <Card><h3 className="font-medium mb-3">Priority records (assistive risk score)</h3>
        {s.priority.length ? s.priority.map((a) => <div key={a.id} className="py-2 border-b border-white/5 last:border-0 flex justify-between gap-3"><div className="text-sm"><Badge tone="indigo">{a.type}</Badge> <span className="ml-1">{a.summary}</span><div className="text-[11px] text-slate-500 mt-0.5">{fmt(a.timestamp)} · {a.flags.join(', ')}</div></div><Risk v={a.risk_score} /></div>) : <Empty>Nothing prioritised.</Empty>}</Card>
      <Card><h3 className="font-medium mb-3 flex items-center gap-2"><Users size={16} />Communication relationships</h3>
        {rel.length ? <table className="w-full"><thead><tr><th>Contact</th><th>SMS in/out</th><th>Calls</th><th>Last</th></tr></thead><tbody>{rel.slice(0, 8).map((r) => <tr key={r.number}><td>{r.name}<div className="text-xs font-mono text-slate-500">{r.number}</div></td><td>{r.sms_in}/{r.sms_out}</td><td>{r.calls} <span className="text-xs text-slate-500">({r.call_seconds}s)</span></td><td className="text-xs text-slate-400">{fmt(r.last)}</td></tr>)}</tbody></table> : <Empty>No SMS/call data.</Empty>}</Card>
    </div>
  )
}

function EvidenceTab({ id, c, onChange }) {
  const [rows, setRows] = useState([]), [open, setOpen] = useState(false), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const [cust, setCust] = useState(null), [msg, setMsg] = useState(null)
  const [f, setF] = useState({ file: null, source: '', description: '', acquired_at: '', expected_sha256: '' })
  const load = useCallback(() => api.evidence(id).then(setRows), [id])
  useEffect(() => { load() }, [load])
  useEffect(() => { if (!rows.some((r) => r.status === 'processing' || r.status === 'registered')) return; const t = setInterval(load, 2000); return () => clearInterval(t) }, [rows, load])
  const upload = async () => {
    setErr(''); setBusy(true)
    try {
      const fd = new FormData(); fd.append('file', f.file); fd.append('source', f.source); fd.append('description', f.description)
      if (f.acquired_at) fd.append('acquired_at', f.acquired_at); if (f.expected_sha256) fd.append('expected_sha256', f.expected_sha256)
      await api.upload(id, fd); setOpen(false); setF({ file: null, source: '', description: '', acquired_at: '', expected_sha256: '' }); load(); onChange()
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  const verify = async (e) => { const r = await api.verify(e.id); setMsg({ id: e.id, ...r }); load() }
  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center"><h3 className="font-medium">Evidence inventory</h3><button className="btn-primary" onClick={() => setOpen(true)} disabled={c.status === 'closed'}><Upload size={16} />Register evidence</button></div>
      {msg && <div className={`glass px-4 py-3 text-sm ${msg.result === 'PASS' ? 'text-emerald-300' : 'text-rose-300'}`}>Integrity {msg.result}: stored <span className="font-mono text-xs">{msg.stored_sha256.slice(0, 20)}…</span> vs current <span className="font-mono text-xs">{msg.current_sha256.slice(0, 20)}…</span></div>}
      <Card className="p-0 overflow-auto">{rows.length ? <table className="w-full"><thead><tr><th>ID</th><th>File</th><th>SHA-256</th><th>Size</th><th>Status</th><th>Integrity</th><th>Artifacts</th><th /></tr></thead>
        <tbody>{rows.map((e) => <tr key={e.id}><td className="font-mono text-xs">{e.evidence_uid}</td><td>{e.name}<div className="text-xs text-slate-500">{e.source}</div></td>
          <td className="font-mono text-[11px] text-slate-400 break-all max-w-[220px]">{e.sha256}</td><td>{bytes(e.size)}</td><td><Badge>{e.status}</Badge></td>
          <td>{e.last_verify_result ? <Badge>{e.last_verify_result}</Badge> : <span className="text-slate-600">—</span>}</td><td>{e.artifact_count}</td>
          <td className="whitespace-nowrap space-x-1"><button title="Verify hash" className="btn-ghost !p-2" onClick={() => verify(e)}><ShieldCheck size={15} /></button>
            <button title="Re-process" className="btn-ghost !p-2" onClick={() => api.process(e.id).then(load)}><RefreshCw size={15} /></button>
            <button title="Chain of custody" className="btn-ghost !p-2" onClick={() => api.custody(e.id).then(setCust)}><History size={15} /></button></td></tr>)}</tbody></table> : <Empty>No evidence registered. Upload the synthetic dataset ZIP to begin.</Empty>}</Card>
      {open && <Modal title="Register evidence" onClose={() => setOpen(false)}><Err e={err} />
        <Field label="Evidence file (.zip / .db / .json)"><input type="file" className="input" onChange={(e) => setF({ ...f, file: e.target.files[0] })} /></Field>
        <Field label="Source description"><input className="input" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} placeholder="Synthetic Android image — fictional employee device" /></Field>
        <Field label="Acquired at (optional)"><input type="datetime-local" className="input" onChange={(e) => setF({ ...f, acquired_at: e.target.value ? e.target.value + ':00' : '' })} /></Field>
        <Field label="Expected SHA-256 (optional — rejects on mismatch)"><input className="input font-mono text-xs" value={f.expected_sha256} onChange={(e) => setF({ ...f, expected_sha256: e.target.value })} /></Field>
        <button className="btn-primary w-full justify-center" disabled={!f.file || busy} onClick={upload}>{busy ? 'Hashing & registering…' : 'Register & analyse'}</button></Modal>}
      {cust && <Modal wide title={`Chain of custody — ${cust.evidence_uid}`} onClose={() => setCust(null)}>
        <div className={`text-sm mb-4 ${cust.chain.valid ? 'text-emerald-300' : 'text-rose-300'}`}>{cust.chain.valid ? `✔ Hash chain valid (${cust.chain.events} events)` : `✖ Chain broken at event ${cust.chain.broken_at_event}`}</div>
        <ol className="relative border-l border-white/10 ml-2 space-y-4">{cust.events.map((e) => <li key={e.id} className="ml-4"><span className="absolute -left-[5px] h-2.5 w-2.5 rounded-full bg-cyan-400" />
          <div className="text-sm font-medium">{e.action} <span className="text-slate-500 font-normal">· {e.actor}</span></div><div className="text-xs text-slate-500">{fmt(e.timestamp)}</div>
          <div className="text-xs text-slate-300 break-words">{e.notes}</div><div className="font-mono text-[10px] text-slate-600">#{e.hash.slice(0, 24)}</div></li>)}</ol></Modal>}
    </div>
  )
}

function ArtifactsTab({ id, flag }) {
  const [p, setP] = useState({ q: '', types: '', start: '', end: '', min_risk: '', indicator: '', sort: 'time', page: 1 }), [data, setData] = useState(null), [sel, setSel] = useState(null)
  const load = useCallback(() => { const q = { ...p, page_size: 50 }; ['start', 'end'].forEach((k) => { if (q[k]) q[k] += ':00' }); api.artifacts(id, q).then(setData) }, [id, p])
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t) }, [load])
  const toggle = (t) => { const cur = p.types ? p.types.split(',') : []; const n = cur.includes(t) ? cur.filter((x) => x !== t) : [...cur, t]; setP({ ...p, types: n.join(','), page: 1 }) }
  const open = async (a) => setSel(await api.artifact(id, a.id))
  return (
    <div className="space-y-4">
      <Card>
        <div className="grid md:grid-cols-4 gap-3">
          <div className="relative md:col-span-2"><Search size={15} className="absolute left-3 top-3 text-slate-500" /><input className="input !pl-9" placeholder="Keyword search…" value={p.q} onChange={(e) => setP({ ...p, q: e.target.value, page: 1 })} /></div>
          <input className="input" placeholder="Indicator (domain, email, IP, phone)" value={p.indicator} onChange={(e) => setP({ ...p, indicator: e.target.value, page: 1 })} />
          <select className="input" value={p.sort} onChange={(e) => setP({ ...p, sort: e.target.value })}><option value="time">Sort: time</option><option value="risk">Sort: risk</option></select>
          <input type="datetime-local" className="input" onChange={(e) => setP({ ...p, start: e.target.value, page: 1 })} title="From (UTC)" />
          <input type="datetime-local" className="input" onChange={(e) => setP({ ...p, end: e.target.value, page: 1 })} title="To (UTC)" />
          <input type="number" className="input" placeholder="Min risk (0-100)" onChange={(e) => setP({ ...p, min_risk: e.target.value, page: 1 })} />
        </div>
        <div className="flex flex-wrap gap-2 mt-3">{TYPES.map((t, i) => <button key={t} onClick={() => toggle(t)} className={`px-3 py-1 rounded-full text-xs border ${p.types.split(',').includes(t) ? 'text-white border-transparent' : 'text-slate-400 border-white/10 hover:border-white/30'}`} style={p.types.split(',').includes(t) ? { background: COLORS[i % 9] } : {}}>{t}</button>)}</div>
      </Card>
      <Card className="p-0 overflow-auto">{!data ? <Empty>Loading…</Empty> : !data.items.length ? <Empty>No artifacts match.</Empty> :
        <table className="w-full"><thead><tr><th>Time (UTC)</th><th>Type</th><th>Summary</th><th>Risk</th><th /></tr></thead><tbody>
          {data.items.map((a) => <tr key={a.id} className="cursor-pointer" onClick={() => open(a)}><td className="text-xs text-slate-400 whitespace-nowrap">{fmt(a.timestamp)}</td><td><Badge tone="indigo">{a.type}</Badge></td>
            <td>{a.summary}<div className="text-[11px] text-slate-600 truncate max-w-xl">{a.flags.join(' · ')}</div></td><td><Risk v={a.risk_score} /></td>
            <td><button className="btn-ghost !p-1.5" title="Create finding" onClick={(e) => { e.stopPropagation(); flag(a) }}><Link2 size={14} /></button></td></tr>)}</tbody></table>}</Card>
      {data && <div className="flex items-center justify-between text-sm text-slate-400"><span>{data.total} records</span>
        <span className="space-x-2"><button className="btn-ghost" disabled={p.page <= 1} onClick={() => setP({ ...p, page: p.page - 1 })}>Prev</button><span>Page {p.page}</span><button className="btn-ghost" disabled={p.page * 50 >= data.total} onClick={() => setP({ ...p, page: p.page + 1 })}>Next</button></span></div>}
      {sel && <Modal wide title={`Artifact #${sel.id} · ${sel.type}`} onClose={() => setSel(null)}>
        <div className="text-xs text-slate-400 mb-3">Source: <span className="font-mono">{sel.source_path}</span> · Evidence {sel.evidence_uid}<br />Artifact hash <span className="font-mono">{sel.hash}</span></div>
        <pre className="bg-black/40 border border-white/10 rounded-xl p-3 text-xs font-mono overflow-auto max-h-96">{JSON.stringify(sel.content, null, 2)}</pre>
        {sel.content?.gps_latitude && <p className="text-xs text-amber-300 mt-2">Sensitive: GPS coordinates present in EXIF.</p>}</Modal>}
    </div>
  )
}

function TimelineTab({ id, c }) {
  const [gap, setGap] = useState(10), [d, setD] = useState(null), [win, setWin] = useState(false)
  useEffect(() => { const p = { cluster_gap_min: gap }; if (win && c.incident_start) { p.start = c.incident_start; p.end = c.incident_end } api.timeline(id, p).then(setD) }, [id, gap, win, c])
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3 items-center"><label className="text-sm text-slate-400">Cluster gap (min)</label>
        <input type="number" className="input !w-24" value={gap} min={0} onChange={(e) => setGap(+e.target.value)} />
        <label className="text-sm text-slate-400 flex items-center gap-2"><input type="checkbox" checked={win} disabled={!c.incident_start} onChange={(e) => setWin(e.target.checked)} />Incident window only</label></div>
      {!d ? <Empty>Loading…</Empty> : (d.clusters || [{ events: d.events }]).map((cl, i) => (
        <Card key={i}>{cl.start && <div className="flex justify-between text-xs text-slate-400 mb-3"><span>{fmt(cl.start)} → {fmt(cl.end)} · {cl.count} events · {cl.types.join(', ')}</span><Risk v={cl.max_risk} /></div>}
          <ol className="relative border-l border-white/10 ml-2 space-y-3">{cl.events.map((e) => <li key={e.id} className="ml-4"><span className="absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full" style={{ background: COLORS[TYPES.indexOf(e.type) % 9] }} />
            <div className="text-sm"><span className="text-xs text-slate-500 mr-2">{fmt(e.timestamp).slice(11, 19)}</span><Badge tone="indigo">{e.type}</Badge> <span className="ml-1">{e.summary}</span></div></li>)}</ol></Card>))}
    </div>
  )
}

function FindingsTab({ id, draft, clear, onChange }) {
  const [rows, setRows] = useState([]), [f, setF] = useState({ title: '', description: '', severity: 'medium', refs: '' }), [err, setErr] = useState('')
  const load = useCallback(() => api.findings(id).then(setRows), [id])
  useEffect(() => { load() }, [load])
  useEffect(() => { if (draft) setF((x) => ({ ...x, refs: [x.refs, draft.id].filter(Boolean).join(','), title: x.title || `Observation: ${draft.summary.slice(0, 60)}` })) }, [draft])
  const save = async () => {
    setErr('')
    try { await api.addFinding(id, { title: f.title, description: f.description, severity: f.severity, evidence_refs: f.refs.split(',').map((s) => parseInt(s)).filter(Boolean) }); setF({ title: '', description: '', severity: 'medium', refs: '' }); clear(); load(); onChange() }
    catch (e) { setErr(e.message) }
  }
  return (
    <div className="grid lg:grid-cols-5 gap-4">
      <Card className="lg:col-span-2 h-fit"><h3 className="font-medium mb-3 flex items-center gap-2"><Plus size={16} />New finding / note</h3><Err e={err} />
        <Field label="Title"><input className="input" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
        <Field label="Severity"><select className="input" value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}>{['info', 'low', 'medium', 'high', 'critical'].map((s) => <option key={s}>{s}</option>)}</select></Field>
        <Field label="Description (technical observation — not a legal conclusion)"><textarea className="input h-28" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <Field label="Artifact IDs (comma-separated; use the link button in Artifacts)"><input className="input font-mono" value={f.refs} onChange={(e) => setF({ ...f, refs: e.target.value })} /></Field>
        <button className="btn-primary w-full justify-center" disabled={!f.title} onClick={save}>Save finding</button></Card>
      <div className="lg:col-span-3 space-y-3">{rows.length ? rows.map((r) => <Card key={r.id}><div className="flex justify-between"><div className="font-medium">{r.title}</div><Badge>{r.severity}</Badge></div>
        <p className="text-sm text-slate-300 mt-1 whitespace-pre-wrap">{r.description}</p><div className="text-xs text-slate-500 mt-2 flex justify-between"><span>{r.created_by} · {fmt(r.created_at)} · refs: {r.evidence_refs.join(', ') || 'none'}</span>
          <button className="text-rose-300 hover:text-rose-200" onClick={() => api.delFinding(id, r.id).then(load)}><Trash2 size={14} /></button></div></Card>) : <Empty>No findings yet.</Empty>}</div>
    </div>
  )
}

function ReportTab({ id, c }) {
  const [last, setLast] = useState(null), [err, setErr] = useState('')
  const dl = async (fmtName) => {
    setErr('')
    try { const { blob, sha } = await api.report(id, fmtName); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `${c.case_number}-report.${fmtName}`; a.click(); setLast({ fmt: fmtName, sha }) } catch (e) { setErr(e.message) }
  }
  return (
    <Card><h3 className="font-medium mb-1">Report builder</h3><p className="text-sm text-slate-400 mb-4">Exports include case ID, evidence hashes, custody validity, artifact statistics, findings with source references and generation metadata.</p><Err e={err} />
      <div className="flex flex-wrap gap-3">{[['pdf', 'PDF report'], ['json', 'JSON summary'], ['csv', 'CSV artifacts']].map(([k, l]) => <button key={k} className="btn-primary" onClick={() => dl(k)}><FileDown size={16} />{l}</button>)}</div>
      {last && <p className="text-xs text-slate-400 mt-4">Last export ({last.fmt}) SHA-256: <span className="font-mono">{last.sha}</span></p>}</Card>
  )
}
