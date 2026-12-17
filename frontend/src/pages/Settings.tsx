import { useEffect, useState } from 'react'
import { useAuth } from '../contexts/AuthContext'
import { AuthAPI, CameraAPI, RecognitionAPI, SettingsAPI, errMsg } from '../services/api'
import { Button, Card, Field, Input, NoticeBox, Notice, PageTitle, Select, SectionHeading } from '../components/ui'

export default function Settings() {
  const { user, logout } = useAuth()
  const [pw, setPw] = useState({ current: '', next: '', repeat: '' })
  const [vals, setVals] = useState<any>(null)
  const [limits, setLimits] = useState<any>({})
  const [model, setModel] = useState<any>(null)
  const [providers, setProviders] = useState<any[]>([])
  const [camera, setCamera] = useState({ kind: 'webcam', source: '0' })
  const [probe, setProbe] = useState<any>(null)
  const [notice, setNotice] = useState<Notice>(null)
  const staff = user?.role !== 'student'
  useEffect(() => {
    if (staff) {
      SettingsAPI.get().then(r => { setVals(r.data.values); setLimits(r.data.limits) }).catch(() => { })
      RecognitionAPI.status().then(r => setModel(r.data)).catch(() => { })
      CameraAPI.providers().then(r => setProviders(r.data)).catch(() => { })
    }
  }, [])
  const change = async (e: React.FormEvent) => {
    e.preventDefault()
    if (pw.next !== pw.repeat) return setNotice({ kind: 'error', text: 'New passwords do not match.' })
    try { await AuthAPI.changePassword(pw.current, pw.next); alert('Password changed. Please sign in again.'); await logout() } catch (ex) { setNotice({ kind: 'error', text: errMsg(ex) }) }
  }
  const save = async () => { try { const r = await SettingsAPI.update(vals); setVals(r.data.values); setNotice({ kind: 'ok', text: 'Settings saved (audited).' }) } catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) } }
  const testCamera = async () => {
    try { const r = await CameraAPI.probe(camera.kind, camera.source); setProbe(r.data) }
    catch (e) { setProbe(null); setNotice({ kind: 'error', text: errMsg(e) }) }
  }
  return <>
    <PageTitle title="Settings & Account" subtitle="Manage account security, recognition configuration and privacy." />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <Card><SectionHeading eyebrow="Account security" title="Change password" description="Changing your password signs you out of all sessions." />
      <form onSubmit={change} className="grid md:grid-cols-4 gap-3 items-end">
        <Field label="Current password"><Input type="password" autoComplete="current-password" required value={pw.current} onChange={e => setPw({ ...pw, current: e.target.value })} /></Field>
        <Field label="New password"><Input type="password" autoComplete="new-password" required value={pw.next} onChange={e => setPw({ ...pw, next: e.target.value })} /></Field>
        <Field label="Repeat new password"><Input type="password" autoComplete="new-password" required value={pw.repeat} onChange={e => setPw({ ...pw, repeat: e.target.value })} /></Field>
        <Button type="submit">Change password</Button></form>
      <p className="text-xs text-slate-500 mt-2">At least 10 characters with upper- and lower-case letters, a digit and a symbol. Changing it signs you out everywhere.</p></Card>
    {staff && vals && <Card><div className="mb-4 text-base font-semibold tracking-tight text-slate-900">Attendance & recognition settings {user?.role !== 'admin' && <span className="text-xs text-slate-500">(read-only; administrators can change these)</span>}</div>
      <div className="grid md:grid-cols-3 gap-3 items-end">
        {Object.keys(vals).map(k => <Field key={k} label={`${limits[k]?.description || k} (${limits[k]?.min}–${limits[k]?.max})`}>
          <Input type="number" step="0.01" disabled={user?.role !== 'admin'} value={vals[k]} onChange={e => setVals({ ...vals, [k]: Number(e.target.value) })} /></Field>)}
        {user?.role === 'admin' && <Button onClick={save}>Save</Button>}</div>
      {model && <p className="text-sm mt-3">Recognition model: <b>{model.embedding_model}</b> — {model.status === 'ready' ? 'genuine model loaded' : 'not installed (biometric features disabled)'}</p>}</Card>}
    {staff && <Card><div className="mb-3 text-base font-semibold tracking-tight text-slate-900">Camera connectivity</div>
      <p className="text-sm text-slate-500 mb-3">Probe a webcam, ESP32-CAM or CCTV stream. No frame is stored or returned.</p>
      <div className="grid md:grid-cols-3 gap-3 items-end">
        <Field label="Provider"><Select value={camera.kind} onChange={e => setCamera({ ...camera, kind: e.target.value })}>
          {(providers.length ? providers : [{ kind: 'webcam', source: '0', description: 'Local camera' }]).map(p => <option key={p.kind} value={p.kind}>{p.kind} — {p.description}</option>)}
        </Select></Field>
        <Field label="Source"><Input value={camera.source} onChange={e => setCamera({ ...camera, source: e.target.value })} placeholder="0 or http://esp32-cam.local/stream" /></Field>
        <Button variant="secondary" onClick={testCamera}>Test camera</Button>
      </div>
      {probe && <div className={`text-sm mt-3 p-2 rounded border ${probe.frame_received ? 'bg-emerald-50 border-emerald-200' : 'bg-amber-50 border-amber-200'}`}>
        <b>{probe.kind}</b> {probe.source}: {probe.frame_received ? `frame ${probe.frame_size?.join('×')} received` : probe.message}
        {probe.status?.warning && <span className="block text-xs text-amber-800">{probe.status.warning}</span>}
      </div>}
    </Card>}
    <Card><div className="mb-3 text-base font-semibold tracking-tight text-slate-900">Privacy</div>
      <ul className="text-sm text-slate-600 list-disc pl-5 space-y-1">
        <li>Face images captured for enrollment are converted to templates; the images themselves are not stored.</li>
        <li>Face templates are never returned by any API and are deleted on request by an administrator (audited).</li>
        <li>Uploaded CCTV/replay videos are deleted immediately after processing.</li>
        <li>Manual attendance is always available as an alternative to face recognition.</li>
      </ul></Card>
  </>
}
