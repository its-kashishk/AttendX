import { useEffect, useState } from 'react'
import { Menu, LogOut } from 'lucide-react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './contexts/AuthContext'
import Sidebar from './components/Sidebar'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Students from './pages/Students'
import StudentProfile from './pages/StudentProfile'
import Enrollment from './pages/Enrollment'
import LiveRecognition from './pages/LiveRecognition'
import Sessions from './pages/Sessions'
import LiveAttendance from './pages/LiveAttendance'
import Daily from './pages/Daily'
import Monthly from './pages/Monthly'
import Percentage from './pages/Percentage'
import Alerts from './pages/Alerts'
import CCTV from './pages/CCTV'
import Approvals from './pages/Approvals'
import Correction from './pages/Correction'
import Reports from './pages/Reports'
import AnalyticsPage from './pages/Analytics'
import Audit from './pages/Audit'
import Settings from './pages/Settings'
import Admin from './pages/Admin'
import MyAttendance from './pages/MyAttendance'
import UnknownFaces from './pages/UnknownFaces'
import { NAV } from './components/Sidebar'
import { useLocation } from 'react-router-dom'

function Protected({children}:{children:React.ReactNode}){
  const {user, loading} = useAuth()
  if(loading) return <div role="status" className="flex min-h-screen items-center justify-center text-sm font-medium text-slate-600">Loading AttendX…</div>
  if(!user) return <Navigate to="/login" replace/>
  return <>{children}</>
}

/** Hides pages the current role cannot use. The backend enforces the same rules independently. */
function RoleGate({children}:{children:React.ReactNode}){
  const {user} = useAuth()
  const {pathname} = useLocation()
  const base = '/' + (pathname.split('/')[1] || '')
  const item = NAV.find(n => n.to === base)
  if(user && item && !item.roles.includes(user.role)) return <Navigate to={user.role==='student' ? '/my-attendance' : '/'} replace/>
  return <>{children}</>
}

function Layout(){
  const {user, logout} = useAuth()
  const { pathname } = useLocation()
  const currentPage = NAV.find(item => item.to === '/' + (pathname.split('/')[1] || ''))?.label || (pathname === '/' ? 'Dashboard' : 'Workspace')
  const [menuOpen, setMenuOpen] = useState(false)
  useEffect(() => {
    if (!menuOpen) return
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') setMenuOpen(false) }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [menuOpen])
  return (
    <div className="attendx-shell flex min-h-screen bg-white lg:min-h-screen lg:overflow-hidden">
      <Sidebar open={menuOpen} onClose={() => setMenuOpen(false)}/>
      <div className="flex min-w-0 flex-1 flex-col bg-[#f1eff9] lg:overflow-y-auto">
        <header className="sticky top-0 z-20 flex h-[72px] items-center justify-between gap-3 border-b border-[#e6e2f2] bg-[#f9f8fd]/95 px-4 sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-3"><button id="navigation-toggle" type="button" aria-label="Open navigation" aria-controls="main-navigation" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)} className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"><Menu size={20}/></button><img src="/attendx-logo.jpeg" alt="" className="h-8 w-8 shrink-0 object-contain" aria-hidden="true"/><div className="min-w-0 truncate text-sm font-semibold text-[#1F2937]"><span className="hidden font-medium text-[#8b829c] sm:inline">Workspace <span className="mx-2 text-[#c4bbd4]">/</span></span>{currentPage}</div></div>
          <div className="flex min-w-0 items-center gap-3 text-sm"><span aria-hidden="true" className="hidden h-9 w-9 items-center justify-center rounded-full border border-[#e9e0f7] bg-[#f5f1fb] text-xs font-semibold text-[#6032a5] sm:flex">{user?.full_name?.slice(0,1)?.toUpperCase()}</span><div className="hidden min-w-0 text-right sm:block"><div className="truncate font-medium text-slate-700">{user?.full_name}</div><div className="text-xs capitalize text-slate-500">{user?.role}</div></div>
            <button onClick={()=>{logout()}} className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-[#e5e0eb] bg-white px-3 text-xs font-medium text-[#625970] transition-colors hover:border-[#d0c4de] hover:bg-[#faf8fc]"><LogOut size={15} aria-hidden="true"/> Logout</button>
          </div>
        </header>
        <main className="w-full max-w-[1440px] mx-auto space-y-5 p-4 sm:p-6 lg:p-8">
          <RoleGate><Routes>
            <Route path="/" element={<Dashboard/>} />
            <Route path="/students" element={<Students/>} />
            <Route path="/students/:id" element={<StudentProfile/>} />
            <Route path="/enroll" element={<Enrollment/>} />
            <Route path="/live" element={<LiveRecognition/>} />
            <Route path="/unknown-faces" element={<UnknownFaces/>} />
            <Route path="/sessions" element={<Sessions/>} />
            <Route path="/live-attendance" element={<LiveAttendance/>} />
            <Route path="/daily" element={<Daily/>} />
            <Route path="/monthly" element={<Monthly/>} />
            <Route path="/percentage" element={<Percentage/>} />
            <Route path="/alerts" element={<Alerts/>} />
            <Route path="/cctv" element={<CCTV/>} />
            <Route path="/approvals" element={<Approvals/>} />
            <Route path="/correction" element={<Correction/>} />
            <Route path="/reports" element={<Reports/>} />
            <Route path="/analytics" element={<AnalyticsPage/>} />
            <Route path="/audit" element={<Audit/>} />
            <Route path="/settings" element={<Settings/>} />
            <Route path="/admin" element={<Admin/>} />
            <Route path="/my-attendance" element={<MyAttendance/>} />
            <Route path="*" element={<Navigate to="/" replace/>} />
          </Routes></RoleGate>
        </main>
      </div>
    </div>
  )
}

export default function App(){
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login/>} />
          <Route path="/*" element={<Protected><Layout/></Protected>} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
