import { useEffect, useRef, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { LayoutDashboard, Users, Camera, Calendar, ClipboardList, BarChart2, FileText, Settings, Video, AlertTriangle, CheckSquare, Edit3, History, Layers, Shield, UserCircle, X, PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { Role, useAuth } from '../contexts/AuthContext'

const S: Role[] = ['admin', 'faculty']
export const NAV: { to: string, label: string, icon: typeof LayoutDashboard, roles: Role[], group: string }[] = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, roles: S, group: 'Overview' },
  { to: '/my-attendance', label: 'My Attendance', icon: UserCircle, roles: ['student'], group: 'Overview' },
  { to: '/students', label: 'Students', icon: Users, roles: S, group: 'People' },
  { to: '/enroll', label: 'Face Enrollment', icon: Camera, roles: S, group: 'People' },
  { to: '/sessions', label: 'Sessions', icon: Calendar, roles: S, group: 'Attendance' },
  { to: '/live', label: 'Live PAD Demo', icon: Video, roles: S, group: 'Attendance' },
  { to: '/unknown-faces', label: 'Unknown Faces', icon: AlertTriangle, roles: S, group: 'Attendance' },
  { to: '/live-attendance', label: 'Session Attendance', icon: ClipboardList, roles: S, group: 'Attendance' },
  { to: '/daily', label: 'Daily Attendance', icon: ClipboardList, roles: S, group: 'Attendance' },
  { to: '/monthly', label: 'Monthly Attendance', icon: Calendar, roles: S, group: 'Attendance' },
  { to: '/percentage', label: 'Attendance %', icon: BarChart2, roles: S, group: 'Attendance' },
  { to: '/alerts', label: 'Low Attendance', icon: AlertTriangle, roles: S, group: 'Attendance' },
  { to: '/cctv', label: 'CCTV Attendance', icon: Layers, roles: S, group: 'Attendance' },
  { to: '/approvals', label: 'Approvals', icon: CheckSquare, roles: S, group: 'Attendance' },
  { to: '/correction', label: 'Corrections', icon: Edit3, roles: S, group: 'Attendance' },
  { to: '/reports', label: 'Reports', icon: FileText, roles: S, group: 'Insights' },
  { to: '/analytics', label: 'Analytics', icon: BarChart2, roles: S, group: 'Insights' },
  { to: '/audit', label: 'Audit Trail', icon: History, roles: ['admin'], group: 'Insights' },
  { to: '/settings', label: 'Settings', icon: Settings, roles: ['admin', 'faculty'], group: 'Workspace' },
  { to: '/admin', label: 'Administration', icon: Shield, roles: ['admin'], group: 'Workspace' },
]

export default function Sidebar({ open, onClose }: { open: boolean, onClose: () => void }) {
  const { user } = useAuth()
  const [collapsed, setCollapsed] = useState(false)
  const asideRef = useRef<HTMLElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    closeRef.current?.focus()
    const trap = (event: KeyboardEvent) => {
      if (event.key !== 'Tab' || !asideRef.current) return
      const focusable = Array.from(asideRef.current.querySelectorAll<HTMLElement>('a[href], button:not([disabled])')).filter(el => el.getClientRects().length > 0)
      if (!focusable.length) return
      const first = focusable[0], last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', trap)
    return () => { document.removeEventListener('keydown', trap); document.getElementById('navigation-toggle')?.focus() }
  }, [open])
  const role = user?.role as Role
  const items = NAV.filter(n => n.roles.includes(role))
  const groups = [...new Set(items.map(n => n.group))]
  return <>
    {open && <button type="button" aria-label="Close navigation" className="fixed inset-0 z-30 bg-[#2d2144]/40 lg:hidden" onClick={onClose} />}
    <aside ref={asideRef} id="main-navigation" aria-label="Main navigation" className={`fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-[#33234b] ${collapsed ? 'lg:w-[76px]' : 'lg:w-60'} bg-[#201531] text-white transition-transform duration-200 lg:sticky lg:top-0 lg:h-screen lg:shrink-0 lg:translate-x-0 ${open ? 'visible translate-x-0' : 'invisible -translate-x-full lg:visible'}`}>
      <div className="flex h-20 shrink-0 items-center justify-between border-b border-white/[.08] px-4">
        <div className="flex items-center gap-3"><img src="/attendx-logo.jpeg" alt="" className="h-11 w-11 shrink-0 object-contain" aria-hidden="true" />
          <div className={collapsed ? 'lg:hidden' : ''}><div className="text-base font-semibold tracking-tight text-white">AttendX</div><div className="text-[11px] capitalize tracking-wide text-[#b8abc9]">{role} workspace</div></div></div>
        <button ref={closeRef} type="button" onClick={onClose} aria-label="Close navigation" className="rounded-lg p-2 text-[#d0c5dd] hover:bg-white/10 lg:hidden"><X size={20}/></button>
      </div>
      <nav className="flex-1 overflow-y-auto px-3 pb-6" aria-label="Workspace">
        {groups.map(group => <div key={group} className="pt-5"><div className={`px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.15em] text-[#a99db8] ${collapsed ? 'lg:sr-only' : ''}`}>{group}</div>
          <div className="space-y-0.5">{items.filter(n => n.group === group).map(({ to, label, icon: Icon }) =>
            <NavLink key={to} to={to} title={label} end={to === '/'} onClick={onClose} className={({ isActive }) => `flex min-h-9 items-center gap-3 rounded-md px-3 py-2 text-[13px] transition-colors ${isActive ? 'bg-[#6D28D9] font-semibold text-white shadow-[inset_3px_0_0_#d7c4ec]' : 'text-[#c5b9d2] hover:bg-white/[.08] hover:text-white'}`}>
              <Icon size={18} strokeWidth={1.8} className="shrink-0" aria-hidden="true"/><span className={collapsed ? 'lg:sr-only' : ''}>{label}</span>
            </NavLink>)}</div></div>)}
      </nav>
      <div className="hidden border-t border-white/[.08] p-3 lg:block"><div className={`mb-2 flex items-center gap-2 rounded-lg bg-white/[.06] p-2 ${collapsed ? 'justify-center' : ''}`}><div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#7550af] text-xs font-semibold text-white">{user?.full_name?.slice(0,1)?.toUpperCase()}</div><div className={`min-w-0 ${collapsed ? 'lg:hidden' : ''}`}><div className="truncate text-xs font-medium text-white">{user?.full_name}</div><div className="text-[10px] capitalize text-[#b9acc8]">{role}</div></div></div><button type="button" onClick={() => setCollapsed(v => !v)} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!collapsed} className="flex w-full items-center gap-3 rounded-md px-3 py-2 text-xs text-[#c7bbd4] transition hover:bg-white/[.08] hover:text-white">{collapsed ? <PanelLeftOpen size={18}/> : <PanelLeftClose size={18}/>}<span className={collapsed ? 'sr-only' : ''}>Collapse sidebar</span></button></div>
    </aside>
  </>
}
