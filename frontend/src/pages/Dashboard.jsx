import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Briefcase, HardDrive, Layers, Flag, AlertTriangle, Loader } from 'lucide-react'
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import { api } from '../api'
import { Card, Stat, Badge, Empty } from '../components/ui'

export const COLORS = ['#6366f1', '#22d3ee', '#f59e0b', '#f43f5e', '#10b981', '#a78bfa', '#38bdf8', '#fb7185', '#84cc16']

export default function Dashboard() {
  const [d, setD] = useState(null)
  useEffect(() => { api.dashboard().then(setD) }, [])
  if (!d) return <Empty>Loading…</Empty>
  const pie = Object.entries(d.by_type).map(([name, value]) => ({ name, value }))
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-1">Investigator Dashboard</h1>
      <p className="text-sm text-slate-400 mb-6">Overview of your cases, evidence and processing status.</p>
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4 mb-6">
        <Stat icon={Briefcase} label="Cases" value={d.cases} />
        <Stat icon={HardDrive} label="Evidence items" value={d.evidence} tone="cyan" />
        <Stat icon={Layers} label="Processed artifacts" value={d.artifacts} tone="emerald" />
        <Stat icon={Flag} label="Findings" value={d.findings} tone="amber" />
        <Stat icon={AlertTriangle} label="Priority events (risk ≥ 30)" value={d.priority_events} tone="rose" />
        <Stat icon={Loader} label="Processing now" value={d.processing} tone="indigo" />
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Card>
          <h3 className="font-medium mb-3">Artifacts by category</h3>
          {pie.length ? <div className="flex items-center gap-4">
            <div className="h-56 w-56"><ResponsiveContainer><PieChart><Pie data={pie} dataKey="value" innerRadius={55} outerRadius={90} paddingAngle={3} stroke="none">{pie.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Pie><Tooltip contentStyle={{ background: '#0b1120', border: '1px solid #334155', borderRadius: 12 }} /></PieChart></ResponsiveContainer></div>
            <ul className="text-sm space-y-1">{pie.map((p, i) => <li key={p.name} className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: COLORS[i % COLORS.length] }} />{p.name}<span className="text-slate-500">{p.value}</span></li>)}</ul>
          </div> : <Empty>No artifacts yet — upload evidence to a case.</Empty>}
        </Card>
        <Card>
          <h3 className="font-medium mb-3">Recent cases</h3>
          {d.recent_cases.length ? d.recent_cases.map((c) => (
            <Link key={c.id} to={`/cases/${c.id}`} className="flex items-center justify-between py-2.5 border-b border-white/5 last:border-0 hover:text-cyan-300">
              <span><span className="font-mono text-xs text-slate-400 mr-2">{c.case_number}</span>{c.title}</span><Badge>{c.status}</Badge>
            </Link>)) : <Empty>No cases yet.</Empty>}
        </Card>
      </div>
    </div>
  )
}
