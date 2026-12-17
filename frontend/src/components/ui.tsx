import React from 'react'
export const Card: React.FC<{ children: React.ReactNode, className?: string }> = ({ children, className }) => <div className={`min-w-0 bg-white rounded-xl shadow-[0_8px_30px_rgba(31,20,42,0.035)] border border-[#e9e5ed] p-5 sm:p-6 ${className || ''}`}>{children}</div>
export const Badge: React.FC<{ children: React.ReactNode, color?: string }> = ({ children, color }) => <span className={`inline-flex items-center px-2.5 py-1 rounded-md text-[11px] font-semibold tracking-wide whitespace-nowrap ${color || 'bg-slate-100 text-slate-700'}`}>{children}</span>
export const Button: React.FC<React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger' }> = ({ variant = 'primary', className, children, ...props }) => {
  const base = 'min-h-10 px-4 py-2 rounded-lg text-sm font-medium transition-colors inline-flex items-center gap-2 justify-center disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-500'
  const styles = { primary: 'bg-[#6D28D9] text-white shadow-[0_2px_5px_rgba(45,24,92,0.16)] hover:bg-[#4C1D95]', secondary: 'bg-white border border-[#e2ddea] text-slate-700 hover:bg-slate-50', ghost: 'hover:bg-slate-100 text-slate-600', danger: 'bg-red-600 text-white hover:bg-red-700' }[variant]
  return <button className={`${base} ${styles} ${className || ''}`} {...props}>{children}</button>
}
export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>((props, ref) => <input ref={ref} {...props} className={`w-full min-h-10 px-3 py-2 rounded-lg border border-[#e2ddea] bg-[#fdfcfe] text-slate-900 placeholder:text-[#a8a1ad] focus:border-[#8866bc] focus:ring-2 focus:ring-violet-200 text-sm ${props.className || ''}`} />)
export const Select: React.FC<React.SelectHTMLAttributes<HTMLSelectElement>> = (props) => <select {...props} className={`min-h-10 max-w-full px-3 py-2 rounded-lg border border-[#e2ddea] text-sm bg-[#fdfcfe] text-slate-900 focus:border-[#8866bc] focus:ring-2 focus:ring-violet-200 ${props.className || ''}`} />
export const Label: React.FC<{ children: React.ReactNode }> = ({ children }) => <label className="block text-xs font-medium text-slate-600 mb-1">{children}</label>
export const Field: React.FC<{ label: string, children: React.ReactNode, className?: string }> = ({ label, children, className }) => <label className={`block min-w-0 ${className || ""}`}><span className="block text-xs font-medium text-slate-600 mb-1.5">{label}</span>{children}</label>
export const PageTitle: React.FC<{ title: string, subtitle?: string, actions?: React.ReactNode }> = ({ title, subtitle, actions }) => (
  <div className="flex flex-wrap items-end justify-between gap-5 border-b border-[#e8e4ec] pb-5"><div className="max-w-4xl"><div className="mb-2 flex items-center gap-2 text-[10px] font-bold uppercase tracking-[0.16em] text-[#887b94]"><span className="h-1.5 w-1.5 rounded-full bg-[#8865b4]"/>AttendX / Workspace</div><h1 className="text-[26px] font-semibold leading-tight tracking-[-.035em] text-[#1F2937]">{title}</h1>{subtitle && <p className="mt-1.5 text-sm leading-6 text-[#77717e]">{subtitle}</p>}</div>{actions}</div>)

export const SectionHeading: React.FC<{ eyebrow?: string, title: string, description?: string, aside?: React.ReactNode }> = ({ eyebrow, title, description, aside }) => <div className="mb-5 flex flex-wrap items-start justify-between gap-4 border-b border-[#f0ecf3] pb-4"><div>{eyebrow && <div className="mb-1 text-[10px] font-semibold uppercase tracking-[.15em] text-[#94859d]">{eyebrow}</div>}<h2 className="text-[15px] font-semibold tracking-tight text-[#2b2333]">{title}</h2>{description && <p className="mt-1 text-xs leading-5 text-[#827988]">{description}</p>}</div>{aside}</div>

export type Notice = { kind: 'ok' | 'error' | 'info', text: string } | null
export const NoticeBox: React.FC<{ notice: Notice, onClose?: () => void }> = ({ notice, onClose }) => {
  if (!notice) return null
  const c = { ok: 'bg-emerald-50 text-emerald-800 border-emerald-200', error: 'bg-red-50 text-red-800 border-red-200', info: 'bg-indigo-50 text-indigo-800 border-indigo-200' }[notice.kind]
  return <div role={notice.kind === 'error' ? 'alert' : 'status'} className={`text-sm p-3 rounded-lg border flex justify-between gap-3 ${c}`}><span>{notice.text}</span>{onClose && <button onClick={onClose} aria-label="Dismiss" className="opacity-60 hover:opacity-100">✕</button>}</div>
}
export const Empty: React.FC<{ children: React.ReactNode, cols?: number }> = ({ children, cols }) => cols ? <tr><td colSpan={cols} className="py-12 text-center text-[#827989]"><span className="inline-flex items-center gap-2 rounded-lg border border-dashed border-[#e7e1ec] bg-[#fbf9fc] px-5 py-3 text-sm">{children}</span></td></tr> : <div className="py-10 text-center text-slate-500 text-sm">{children}</div>
export const Table: React.FC<{ head: string[], children: React.ReactNode }> = ({ head, children }) => (
  <div className="w-full overflow-x-auto" tabIndex={0} aria-label="Scrollable table"><table className="w-full text-sm"><thead><tr className="text-left text-[#82788d] border-b border-[#e9e6ef] bg-[#faf9fc]">{head.map(h => <th key={h} scope="col" className="px-3 py-3 text-[10px] font-semibold uppercase tracking-[0.1em]">{h}</th>)}</tr></thead><tbody className="[&>tr]:border-b [&>tr]:border-[#f0edf4] [&>tr:last-child]:border-0 [&>tr:hover]:bg-[#faf9fc] [&_td]:px-3 [&_td]:py-4">{children}</tbody></table></div>)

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
