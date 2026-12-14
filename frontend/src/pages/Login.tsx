import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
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
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setError('')
    try { await login(email, password); nav('/') } catch (ex) { setError(errMsg(ex, 'Sign-in failed')) } finally { setBusy(false) }
  }
  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-100 p-4">
      <Card className="w-full max-w-sm">
        <h1 className="text-xl font-bold text-slate-900">Sign in</h1>
        <p className="text-sm text-slate-500 mb-5">Face Recognition Attendance Management</p>
        <form onSubmit={submit} className="space-y-4">
          <Field label="Email"><Input type="email" autoComplete="username" required value={email} onChange={e => setEmail(e.target.value)} /></Field>
          <Field label="Password"><Input type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} /></Field>
          <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
          <Button type="submit" className="w-full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</Button>
        </form>
        <p className="text-xs text-slate-500 mt-4">Accounts are created by your administrator.</p>
      </Card>
    </div>)
}
