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
  if(loading) return <div className="p-10">Loading...</div>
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
  return (
    <div className="flex min-h-screen">
      <Sidebar/>
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white border-b flex items-center justify-between px-6 sticky top-0 z-10">
          <div className="font-semibold text-slate-800">Attendance Management</div>
          <div className="flex items-center gap-3 text-sm">
            <span className="text-slate-600">{user?.full_name} • {user?.role}</span>
            <button onClick={()=>{logout()}} className="px-3 py-1 rounded bg-slate-900 text-white text-xs">Logout</button>
          </div>
        </header>
        <main className="p-6 max-w-7xl mx-auto w-full space-y-6">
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
