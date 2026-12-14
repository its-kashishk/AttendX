import React, { createContext, useContext, useEffect, useState } from 'react'
import { AuthAPI } from '../services/api'

export type Role = 'admin' | 'faculty' | 'student'
type User = { id: number, email: string, full_name: string, role: Role, student_id?: number | null }
type AuthCtx = { user: User | null, login: (e: string, p: string) => Promise<void>, logout: () => Promise<void>, loading: boolean }
const Ctx = createContext<AuthCtx>(null as any)

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const clear = () => { localStorage.removeItem('token'); setUser(null) }
  useEffect(() => {
    if (localStorage.getItem('token')) AuthAPI.me().then(r => setUser(r.data)).catch(clear).finally(() => setLoading(false))
    else setLoading(false)
    const onExpired = () => clear()
    window.addEventListener('auth:expired', onExpired)
    return () => window.removeEventListener('auth:expired', onExpired)
  }, [])
  const login = async (email: string, password: string) => {
    const res = await AuthAPI.login(email, password)
    localStorage.setItem('token', res.data.access_token)
    setUser(res.data.user)
  }
  const logout = async () => { try { await AuthAPI.logout() } catch { /* token may already be invalid */ } clear() }
  return <Ctx.Provider value={{ user, login, logout, loading }}>{children}</Ctx.Provider>
}
export const useAuth = () => useContext(Ctx)
