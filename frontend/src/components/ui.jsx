import React from 'react'
import { X } from 'lucide-react'

export const Card = ({ className = '', children }) => <div className={`glass p-5 ${className}`}>{children}</div>

export const Stat = ({ icon: Icon, label, value, tone = 'indigo' }) => {
  const tones = { indigo: 'from-indigo-500/30 text-indigo-300', cyan: 'from-cyan-500/30 text-cyan-300', rose: 'from-rose-500/30 text-rose-300', amber: 'from-amber-500/30 text-amber-300', emerald: 'from-emerald-500/30 text-emerald-300' }
  return (
    <Card className="flex items-center gap-4">
      <div className={`h-11 w-11 rounded-xl bg-gradient-to-br ${tones[tone]} to-transparent grid place-items-center`}><Icon size={20} /></div>
      <div><div className="text-2xl font-semibold tabular-nums">{value ?? '–'}</div><div className="text-xs text-slate-400">{label}</div></div>
    </Card>
  )
}

const BADGE = { PASS: 'emerald', processed: 'emerald', success: 'emerald', active: 'emerald', open: 'cyan', registered: 'cyan', info: 'slate', low: 'cyan', medium: 'amber', in_review: 'amber', processing: 'amber', high: 'rose', critical: 'rose', FAIL: 'rose', failed: 'rose', tampered: 'rose', failure: 'rose', denied: 'rose', disabled: 'slate', closed: 'slate', admin: 'indigo', investigator: 'cyan' }
const COL = { emerald: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30', cyan: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30', amber: 'bg-amber-500/15 text-amber-300 border-amber-500/30', rose: 'bg-rose-500/15 text-rose-300 border-rose-500/30', slate: 'bg-slate-500/15 text-slate-300 border-slate-500/30', indigo: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30' }
export const Badge = ({ children, tone }) => <span className={`inline-block px-2 py-0.5 rounded-full border text-[11px] font-medium ${COL[tone || BADGE[children] || 'slate']}`}>{String(children).replace('_', ' ')}</span>

export const Risk = ({ v }) => {
  const c = v >= 40 ? 'bg-rose-500' : v >= 20 ? 'bg-amber-500' : v > 0 ? 'bg-cyan-500' : 'bg-slate-600'
  return <div className="flex items-center gap-2 w-24"><div className="h-1.5 flex-1 rounded bg-white/10"><div className={`h-1.5 rounded ${c}`} style={{ width: `${Math.min(100, v)}%` }} /></div><span className="text-xs tabular-nums text-slate-400">{Math.round(v)}</span></div>
}

export const Modal = ({ title, onClose, children, wide }) => (
  <div className="fixed inset-0 z-50 grid place-items-center p-4 bg-black/60 backdrop-blur-sm" onClick={onClose}>
    <div className={`glass bg-[#0b1120] p-6 w-full ${wide ? 'max-w-3xl' : 'max-w-lg'} max-h-[88vh] overflow-auto`} onClick={(e) => e.stopPropagation()}>
      <div className="flex items-center justify-between mb-4"><h3 className="text-lg font-semibold">{title}</h3><button onClick={onClose} className="text-slate-400 hover:text-white"><X size={18} /></button></div>
      {children}
    </div>
  </div>
)

export const Field = ({ label, children }) => <label className="block mb-3"><span className="text-xs text-slate-400 mb-1 block">{label}</span>{children}</label>
export const Err = ({ e }) => e ? <div className="mb-3 text-sm text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-xl px-3 py-2">{e}</div> : null
export const Empty = ({ children }) => <div className="text-center text-slate-500 py-10 text-sm">{children}</div>
export const fmt = (s) => s ? new Date(s).toISOString().replace('T', ' ').slice(0, 19) + ' UTC' : '—'
export const bytes = (n) => n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : n > 1024 ? (n / 1024).toFixed(1) + ' KB' : n + ' B'
