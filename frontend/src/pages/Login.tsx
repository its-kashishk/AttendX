import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CalendarDays, ClipboardCheck, BarChart3, ArrowRight, Eye, EyeOff } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { errMsg } from '../services/api'
import { Button, Card, Field, Input, NoticeBox } from '../components/ui'

export default function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setError('')
    try { await login(email, password); nav('/') } catch (ex) { setError(errMsg(ex, 'Sign-in failed')) } finally { setBusy(false) }
  }
  return (
    <div className="min-h-screen bg-[#f7f6fa] lg:grid lg:grid-cols-[minmax(360px,0.9fr)_1.1fr]">
      <aside className="relative hidden min-h-screen overflow-hidden bg-[#211a2b] p-12 text-white lg:flex lg:flex-col xl:p-16">
        <div className="relative z-10 flex items-center gap-3"><img src="/attendx-logo.jpeg" alt="" className="h-12 w-12 object-contain" aria-hidden="true"/><div><div className="text-lg font-semibold tracking-tight">AttendX</div><div className="text-xs text-[#b5abc9]">Attendance management</div></div></div>
        <div aria-hidden="true" className="pointer-events-none absolute -right-40 top-24 h-[520px] w-[520px] rounded-full border border-[#8360ca]/20"></div>
        <div aria-hidden="true" className="pointer-events-none absolute -right-20 top-44 h-[370px] w-[370px] rounded-full border border-[#8360ca]/15"></div>
        <svg aria-hidden="true" viewBox="0 0 260 260" className="pointer-events-none absolute right-[-25px] top-[18%] w-64 text-[#b79cdd] opacity-20 xl:right-6"><circle cx="130" cy="130" r="100" fill="none" stroke="currentColor" strokeWidth="1" strokeDasharray="4 8"/><path d="M75 105V84a12 12 0 0 1 12-12h21M185 105V84a12 12 0 0 0-12-12h-21M75 155v21a12 12 0 0 0 12 12h21M185 155v21a12 12 0 0 1-12 12h-21" fill="none" stroke="currentColor" strokeWidth="2"/><path d="M99 119c0-22 14-39 31-39s31 17 31 39-14 39-31 39-31-17-31-39Zm-16 61c8-15 25-24 47-24s39 9 47 24" fill="none" stroke="currentColor" strokeWidth="1.5"/><path d="M61 130h138" fill="none" stroke="currentColor" strokeWidth="1" strokeDasharray="3 5"/></svg>

        <div className="relative z-10 my-auto max-w-md py-20"><div className="mb-6 inline-flex items-center gap-2 rounded-md border border-[#7653b6]/50 bg-[#2d2049] px-3 py-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#d1bdf6]"><span className="h-1.5 w-1.5 rounded-full bg-[#a477f1]"></span> Your attendance workspace</div>
          <h1 className="text-[38px] font-semibold leading-[1.15] tracking-tight xl:text-[44px]">Smarter attendance.<br/><span className="text-[#c8aceb]">Stronger insights.</span></h1>
          <p className="mt-5 max-w-sm text-sm leading-7 text-[#b6aec5]">Bring attendance, sessions and insights together in one focused workspace.</p>
          <div className="mt-10 space-y-2 border-t border-white/10 pt-6">{[{Icon:CalendarDays,title:'Sessions',detail:'Organize your classes'},{Icon:ClipboardCheck,title:'Attendance',detail:'Review and manage records'},{Icon:BarChart3,title:'Insights',detail:'Explore attendance trends'}].map(({Icon,title,detail})=><div key={title} className="flex items-center gap-3 rounded-lg border border-white/[.08] bg-white/[.035] px-4 py-3"><span className="flex h-9 w-9 items-center justify-center rounded-lg bg-white/[.07] text-[#d2bdec]"><Icon size={16}/></span><span className="flex-1"><span className="block text-xs font-semibold text-[#f8f4fc]">{title}</span><span className="mt-1 block text-xs text-[#b0a4bc]">{detail}</span></span><ArrowRight size={14} className="text-[#a797b7]"/></div>)}</div>
        </div>
        <p className="relative z-10 text-xs text-[#9289a2]">AttendX · Attendance management</p>
      </aside>
      <main className="flex min-h-screen flex-col px-5 py-8 sm:px-10 lg:px-16">
        <div className="flex items-center gap-3 lg:justify-end"><img src="/attendx-logo.jpeg" alt="" className="h-10 w-10 object-contain lg:hidden" aria-hidden="true"/><div className="lg:hidden"><div className="text-base font-semibold text-[#211a30]">AttendX</div><div className="text-xs text-[#82798e]">Attendance management</div></div><span className="ml-auto text-xs font-medium text-[#918a9d] lg:ml-0">Secure workspace access</span></div>
        <div className="mx-auto flex w-full max-w-[400px] flex-1 flex-col justify-center py-12">
          <div className="mb-8"><p className="mb-3 text-[11px] font-bold uppercase tracking-[0.16em] text-[#6c37d5]">Welcome to AttendX</p>
          <h2 className="text-[30px] font-semibold tracking-tight text-[#211a30]">Sign in to your account</h2>
          <p className="mt-2 text-sm leading-6 text-[#807989]">Enter your credentials to access your workspace.</p></div>
          <Card className="w-full !p-6 sm:!p-8 border-t-[3px] border-t-[#7854aa]"><form onSubmit={submit} className="space-y-5">
            <Field label="Email"><Input type="email" autoComplete="username" required value={email} onChange={e => setEmail(e.target.value)} /></Field>
            <div><label htmlFor="login-password" className="mb-1.5 block text-xs font-medium text-slate-600">Password</label><span className="relative block"><Input id="login-password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} className="pr-12" /><button type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} aria-pressed={showPassword} onClick={() => setShowPassword(v => !v)} className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-lg text-[#766c80] hover:text-[#56358b]">{showPassword ? <EyeOff size={17}/> : <Eye size={17}/>}</button></span></div>
            <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
            <Button type="submit" className="w-full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</Button>
          </form><p className="mt-6 border-t border-[#f0edf3] pt-5 text-xs leading-5 text-[#8a8292]">Accounts are created by your administrator.</p></Card>
          <p className="mt-7 text-center text-xs text-[#9c95a4]">AttendX · Attendance management</p>
        </div>
      </main>
    </div>)
}
