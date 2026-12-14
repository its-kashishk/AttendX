import { NavLink } from 'react-router-dom'
import { LayoutDashboard, Users, Camera, Calendar, ClipboardList, BarChart2, FileText, Settings, Video, AlertTriangle, CheckSquare, Edit3, History, Layers, Shield, UserCircle } from 'lucide-react'
import { Role, useAuth } from '../contexts/AuthContext'

const S: Role[] = ['admin', 'faculty']
export const NAV: { to: string, label: string, icon: any, roles: Role[] }[] = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, roles: S },
  { to: '/my-attendance', label: 'My Attendance', icon: UserCircle, roles: ['student'] },
  { to: '/students', label: 'Students', icon: Users, roles: S },
  { to: '/enroll', label: 'Face Enrollment', icon: Camera, roles: S },
  { to: '/sessions', label: 'Sessions', icon: Calendar, roles: S },
  { to: '/live', label: 'Live PAD Demo', icon: Video, roles: S },
  { to: '/unknown-faces', label: 'Unknown Faces', icon: AlertTriangle, roles: S },
  { to: '/live-attendance', label: 'Session Attendance', icon: ClipboardList, roles: S },
  { to: '/daily', label: 'Daily Attendance', icon: ClipboardList, roles: S },
  { to: '/monthly', label: 'Monthly Attendance', icon: Calendar, roles: S },
  { to: '/percentage', label: 'Attendance %', icon: BarChart2, roles: S },
  { to: '/alerts', label: 'Low Attendance', icon: AlertTriangle, roles: S },
  { to: '/cctv', label: 'CCTV Attendance', icon: Layers, roles: S },
  { to: '/approvals', label: 'Approvals', icon: CheckSquare, roles: S },
  { to: '/correction', label: 'Corrections', icon: Edit3, roles: S },
  { to: '/reports', label: 'Reports', icon: FileText, roles: S },
  { to: '/analytics', label: 'Analytics', icon: BarChart2, roles: S },
  { to: '/audit', label: 'Audit Trail', icon: History, roles: ['admin'] },
  { to: '/settings', label: 'Settings', icon: Settings, roles: ['admin', 'faculty'] },
  { to: '/admin', label: 'Administration', icon: Shield, roles: ['admin'] },
]

export default function Sidebar() {
  const { user } = useAuth()
  const role = user?.role as Role
  return (
    <aside className="w-64 bg-white border-r border-slate-200 flex flex-col min-h-screen shrink-0">
      <div className="px-5 py-4 border-b border-slate-200">
        <div className="flex items-center gap-2 font-semibold text-slate-800">
          <span className="w-9 h-9 rounded-lg bg-indigo-600 text-white flex items-center justify-center">AI</span>
          <span className="leading-tight text-sm">Face Attendance</span>
        </div>
        <div className="text-xs text-slate-500 mt-2 capitalize">{role} workspace</div>
      </div>
      <nav className="flex-1 p-3 space-y-0.5 overflow-y-auto">
        {NAV.filter(n => n.roles.includes(role)).map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `flex items-center gap-3 px-3 py-2 rounded-lg text-sm ${isActive ? 'bg-indigo-50 text-indigo-700 font-medium' : 'text-slate-600 hover:bg-slate-50'}`}>
            <Icon size={18} /><span>{label}</span>
          </NavLink>))}
      </nav>
    </aside>
  )
}
