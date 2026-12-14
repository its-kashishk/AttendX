import React from 'react'
export const Card: React.FC<{ children: React.ReactNode, className?: string }> = ({ children, className }) => <div className={`bg-white rounded-xl shadow-sm border border-slate-200 p-5 ${className || ''}`}>{children}</div>
export const Badge: React.FC<{ children: React.ReactNode, color?: string }> = ({ children, color }) => <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium whitespace-nowrap ${color || 'bg-slate-100 text-slate-700'}`}>{children}</span>
export const Button: React.FC<React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger' }> = ({ variant = 'primary', className, children, ...props }) => {
  const base = 'px-4 py-2 rounded-lg text-sm font-medium transition flex items-center gap-2 justify-center disabled:opacity-50 disabled:cursor-not-allowed'
  const styles = { primary: 'bg-indigo-600 text-white hover:bg-indigo-700', secondary: 'bg-white border border-slate-200 hover:bg-slate-50', ghost: 'hover:bg-slate-100 text-slate-600', danger: 'bg-red-600 text-white hover:bg-red-700' }[variant]
  return <button className={`${base} ${styles} ${className || ''}`} {...props}>{children}</button>
}
export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>((props, ref) => <input ref={ref} {...props} className={`w-full px-3 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm ${props.className || ''}`} />)
export const Select: React.FC<React.SelectHTMLAttributes<HTMLSelectElement>> = (props) => <select {...props} className={`px-3 py-2 rounded-lg border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500 ${props.className || ''}`} />
export const Label: React.FC<{ children: React.ReactNode }> = ({ children }) => <label className="block text-xs font-medium text-slate-600 mb-1">{children}</label>
export const Field: React.FC<{ label: string, children: React.ReactNode, className?: string }> = ({ label, children, className }) => <div className={className}><Label>{label}</Label>{children}</div>
export const PageTitle: React.FC<{ title: string, subtitle?: string, actions?: React.ReactNode }> = ({ title, subtitle, actions }) => (
  <div className="flex items-start justify-between gap-4"><div><h1 className="text-2xl font-bold text-slate-900">{title}</h1>{subtitle && <p className="text-sm text-slate-500 mt-1">{subtitle}</p>}</div>{actions}</div>)

export type Notice = { kind: 'ok' | 'error' | 'info', text: string } | null
export const NoticeBox: React.FC<{ notice: Notice, onClose?: () => void }> = ({ notice, onClose }) => {
  if (!notice) return null
  const c = { ok: 'bg-emerald-50 text-emerald-800 border-emerald-200', error: 'bg-red-50 text-red-800 border-red-200', info: 'bg-indigo-50 text-indigo-800 border-indigo-200' }[notice.kind]
  return <div role={notice.kind === 'error' ? 'alert' : 'status'} className={`text-sm p-3 rounded-lg border flex justify-between gap-3 ${c}`}><span>{notice.text}</span>{onClose && <button onClick={onClose} aria-label="Dismiss" className="opacity-60 hover:opacity-100">✕</button>}</div>
}
export const Empty: React.FC<{ children: React.ReactNode, cols?: number }> = ({ children, cols }) => cols ? <tr><td colSpan={cols} className="py-8 text-center text-slate-400">{children}</td></tr> : <div className="py-8 text-center text-slate-400 text-sm">{children}</div>
export const Table: React.FC<{ head: string[], children: React.ReactNode }> = ({ head, children }) => (
  <div className="overflow-auto"><table className="w-full text-sm"><thead><tr className="text-left text-slate-500 border-b">{head.map(h => <th key={h} className="py-2 pr-3 font-medium">{h}</th>)}</tr></thead><tbody className="[&>tr]:border-t [&_td]:py-2 [&_td]:pr-3">{children}</tbody></table></div>)

const statusColors: Record<string, string> = {
  present: 'bg-emerald-50 text-emerald-700', absent: 'bg-red-50 text-red-700', active: 'bg-emerald-50 text-emerald-700',
  scheduled: 'bg-sky-50 text-sky-700', completed: 'bg-slate-100 text-slate-700', cancelled: 'bg-red-50 text-red-700',
  PENDING_REVIEW: 'bg-amber-50 text-amber-800', APPROVED: 'bg-emerald-50 text-emerald-700', REJECTED: 'bg-red-50 text-red-700',
  NEEDS_MANUAL_CHECK: 'bg-orange-50 text-orange-800', PRESENT: 'bg-emerald-50 text-emerald-700', REVIEW_REQUIRED: 'bg-amber-50 text-amber-800',
  PARTIAL_EVIDENCE: 'bg-orange-50 text-orange-800', inactive: 'bg-slate-100 text-slate-500',
}
export const StatusBadge: React.FC<{ value?: string | null }> = ({ value }) => value ? <Badge color={statusColors[value]}>{value.replace(/_/g, ' ')}</Badge> : <span className="text-slate-400">—</span>
export const pct = (v: number | null | undefined) => v === null || v === undefined ? <span className="text-slate-400" title="No eligible completed sessions yet">—</span> : `${v}%`
export const dt = (iso?: string | null) => iso ? new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z').toLocaleString() : '—'
