import axios from 'axios'

const API_BASE = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8000'
export const api = axios.create({ baseURL: API_BASE })

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})
// Expired / revoked token -> tell the AuthContext to sign out.
api.interceptors.response.use((r) => r, (err) => {
  if (err?.response?.status === 401 && !String(err.config?.url || '').includes('/api/auth/login')) {
    window.dispatchEvent(new Event('auth:expired'))
  }
  return Promise.reject(err)
})

/** Human-readable message from any API error (FastAPI detail string, object or validation list). */
export function errMsg(e: any, fallback = 'Request failed'): string {
  const d = e?.response?.data?.detail
  if (!d) return e?.message || fallback
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x: any) => `${(x.loc || []).slice(1).join('.')}: ${x.msg}`).join('; ')
  if (d.message) return d.errors?.length ? `${d.message} ${d.errors.join('; ')}` : d.message
  return JSON.stringify(d)
}

export async function download(url: string, params: any, fallbackName: string) {
  const r = await api.get(url, { params, responseType: 'blob' })
  const cd = r.headers['content-disposition'] || ''
  const m = /filename="?([^"]+)"?/.exec(cd)
  const a = document.createElement('a')
  a.href = URL.createObjectURL(r.data)
  a.download = m ? m[1] : fallbackName
  a.click()
  URL.revokeObjectURL(a.href)
}

export const AuthAPI = {
  login: (email: string, password: string) => api.post('/api/auth/login', { email, password }),
  logout: () => api.post('/api/auth/logout'),
  me: () => api.get('/api/auth/me'),
  changePassword: (current_password: string, new_password: string) => api.post('/api/auth/change-password', { current_password, new_password }),
}
export const UserAPI = {
  list: (role?: string) => api.get('/api/users/', { params: { role } }),
  create: (d: any) => api.post('/api/users/', d),
  update: (id: number, d: any) => api.patch(`/api/users/${id}`, d),
  activate: (id: number) => api.post(`/api/users/${id}/activate`),
  deactivate: (id: number) => api.post(`/api/users/${id}/deactivate`),
  resetPassword: (id: number, new_password: string) => api.post(`/api/users/${id}/reset-password`, { new_password }),
}
export const StudentAPI = {
  list: (params: any = {}) => api.get('/api/students/', { params }),
  get: (id: number) => api.get(`/api/students/${id}`),
  create: (d: any) => api.post('/api/students/', d),
  update: (id: number, d: any) => api.put(`/api/students/${id}`, d),
  deactivate: (id: number) => api.post(`/api/students/${id}/deactivate`),
  reactivate: (id: number) => api.post(`/api/students/${id}/reactivate`),
  enroll: (id: number, images: string[]) => api.post(`/api/students/${id}/enroll`, { images }),
  status: (id: number) => api.get(`/api/students/${id}/enrollment-status`),
  attendance: (id: number) => api.get(`/api/students/${id}/attendance`),
  deleteBiometrics: (id: number, reason: string) => api.delete(`/api/students/${id}/face-templates`, { data: { reason } }),
}
export const CourseAPI = {
  list: () => api.get('/api/courses/'),
  create: (d: any) => api.post('/api/courses/', d),
  remove: (id: number) => api.delete(`/api/courses/${id}`),
}
export const SectionAPI = {
  list: () => api.get('/api/sections/'),
  create: (d: any) => api.post('/api/sections/', d),
}
export const AssignmentAPI = {
  list: () => api.get('/api/assignments/'),
  create: (d: any) => api.post('/api/assignments/', d),
  remove: (id: number) => api.delete(`/api/assignments/${id}`),
}
export const SessionAPI = {
  list: (params: any = {}) => api.get('/api/sessions/', { params }),
  get: (id: number) => api.get(`/api/sessions/${id}`),
  create: (d: any) => api.post('/api/sessions/', d),
  start: (id: number) => api.post(`/api/sessions/${id}/start`),
  end: (id: number) => api.post(`/api/sessions/${id}/end`),
  cancel: (id: number, reason: string) => api.post(`/api/sessions/${id}/cancel`, { reason }),
}
export const RecognitionAPI = {
  status: () => api.get('/api/recognition/status'),
  recognize: (image: string, session_id?: number) => api.post('/api/recognition/recognize', { image, session_id }),
  demoPreview: (image: string, label?: string) => api.post('/api/recognition/demo-preview', { image, label }),
  demoPreviewList: () => api.get('/api/recognition/demo-preview'),
  demoPreviewReset: () => api.post('/api/recognition/demo-preview/reset'),
  getThreshold: () => api.get('/api/recognition/threshold'),
}
export const AttendanceAPI = {
  list: (params: any = {}) => api.get('/api/attendance/', { params }),
  manual: (d: any) => api.post('/api/attendance/manual', d),
  correct: (d: any) => api.post('/api/attendance/correct', d),
  daily: (params: any) => api.get('/api/attendance/daily', { params }),
  monthly: (params: any) => api.get('/api/attendance/monthly', { params }),
  percentage: (studentId: number) => api.get(`/api/attendance/percentage/${studentId}`),
  percentages: (params: any = {}) => api.get('/api/attendance/percentages', { params }),
  low: (params: any = {}) => api.get('/api/attendance/low-attendance', { params }),
}
export const ReportAPI = {
  attendance: (format: 'csv' | 'xlsx' | 'pdf', params: any) => download('/api/reports/attendance', { ...params, format }, `attendance.${format}`),
}
export const CCTVAPI = {
  schedule: (sid: number) => api.post(`/api/cctv/sessions/${sid}/checkpoints/schedule`),
  checkpoints: (sid: number) => api.get(`/api/cctv/sessions/${sid}/checkpoints`),
  setCheckpointStatus: (sid: number, cid: number, status: string, reason?: string) => api.post(`/api/cctv/sessions/${sid}/checkpoints/${cid}/status`, { status, reason }),
  observe: (sid: number, cid: number, d: any) => api.post(`/api/cctv/sessions/${sid}/checkpoints/${cid}/observe`, d),
  observations: (sid: number) => api.get(`/api/cctv/sessions/${sid}/observations`),
  uploadVideo: (sid: number, file: File) => { const fd = new FormData(); fd.append('file', file); return api.post(`/api/cctv/sessions/${sid}/upload-video`, fd) },
  aggregate: (sid: number) => api.post(`/api/cctv/sessions/${sid}/aggregate`),
  suggestions: (sid: number) => api.get(`/api/cctv/sessions/${sid}/suggestions`),
  pending: () => api.get('/api/cctv/suggestions/pending'),
  history: () => api.get('/api/cctv/suggestions/history'),
  review: (id: number, d: { action: string, reason?: string, final_status?: string }) => api.post(`/api/cctv/suggestions/${id}/review`, d),
}
export const AnalyticsAPI = {
  overview: (params: any = {}) => api.get('/api/analytics/overview', { params }),
  trends: (params: any = {}) => api.get('/api/analytics/trends', { params }),
  sectionWise: (params: any = {}) => api.get('/api/analytics/section-wise', { params }),
  distribution: (params: any = {}) => api.get('/api/analytics/distribution', { params }),
  recent: () => api.get('/api/analytics/recent-activity'),
}
export const AuditAPI = { list: (params?: any) => api.get('/api/audit/', { params }) }
export const SettingsAPI = { get: () => api.get('/api/settings/'), update: (d: any) => api.put('/api/settings/', d) }
export const UnknownFaceAPI = {
  list: (params: any = {}) => api.get('/api/unknown-faces/', { params }),
  stats: () => api.get('/api/unknown-faces/stats'),
  acknowledge: (id: number) => api.post(`/api/unknown-faces/${id}/acknowledge`),
  purge: () => api.delete('/api/unknown-faces/purge'),
}
export const CameraAPI = {
  providers: () => api.get('/api/cameras/providers'),
  probe: (kind: string, source: string) => api.post('/api/cameras/probe', { kind, source }),
}
