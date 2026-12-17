import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarDays, ArrowUpRight } from 'lucide-react'
import { AttendanceAPI, RecognitionAPI, SessionAPI, StudentAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Field, Input, NoticeBox, Notice, PageTitle, Select, StatusBadge, Table } from '../components/ui'
import { useCamera } from '../components/useCamera'
import ModelBanner from '../components/ModelBanner'

/** Attendance of one session, with the manual-attendance alternative for active sessions. */
export default function LiveAttendance() {
  const cam = useCamera()
  const [scanResult, setScanResult] = useState<any>(null)
  const [scanning, setScanning] = useState(false)
  const [modelReady, setModelReady] = useState(false)
  const [sessions, setSessions] = useState<any[]>([])
  const [sid, setSid] = useState<number | ''>('')
  const [rows, setRows] = useState<any[]>([])
  const [students, setStudents] = useState<any[]>([])
  const [reason, setReason] = useState('Manual roll call')
  const [notice, setNotice] = useState<Notice>(null)
  const session = sessions.find(s => s.id === sid)
  useEffect(() => { SessionAPI.list().then(r => { setSessions(r.data); const a = r.data.find((s: any) => s.status === 'active'); if (a) setSid(a.id) }).catch(e => setNotice({ kind: 'error', text: errMsg(e) })) }, [])
  const load = () => {
    if (!sid || !session) { setRows([]); return }
    AttendanceAPI.list({ session_id: sid }).then(r => setRows(r.data)).catch(e => setNotice({ kind: 'error', text: errMsg(e) }))
    StudentAPI.list({ section_id: session.section_id, status: 'active' }).then(r => setStudents(r.data)).catch(e => setNotice({ kind: 'error', text: errMsg(e) }))
  }
  useEffect(load, [sid, sessions])
  const mark = async (studentId: number, status: string) => {
    try { await AttendanceAPI.manual({ session_id: sid, student_id: studentId, status, reason }); load() } catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) }
  }
  const scan = async () => {
    if (!sid || session?.status !== 'active' || scanning) return
    const image = cam.capture()
    if (!image) { setNotice({ kind: 'error', text: 'Camera frame unavailable. Start the camera and try again.' }); return }
    setScanning(true); setScanResult(null); setNotice(null)
    try {
      const response = await RecognitionAPI.recognize(image, sid)
      setScanResult(response.data)
      if (response.data.attendance?.created) load()
    } catch (e) {
      setNotice({ kind: 'error', text: `${errMsg(e)}. If the connection was interrupted, refresh attendance before retrying.` })
    } finally { setScanning(false) }
  }
  const marked = new Map(rows.map(r => [r.student_id, r]))
  return <>
    <PageTitle title="Session Attendance" subtitle="Real attendance records for a session. Manual marking writes to the real DB and requires an active session (this is separate from the PAD demo preview, which never writes attendance)." />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <Card><div className="mb-5 border-b border-[#f0edf4] pb-4"><h2 className="text-base font-semibold tracking-tight text-[#282136]">Session workspace</h2><p className="mt-1 text-xs leading-5 text-[#787282]">Select a session to view its attendance records and available actions.</p></div><div className="flex flex-wrap items-end gap-4">
      <Field label="Session"><Select disabled={scanning} value={sid} onChange={e => { cam.stop(); setScanResult(null); setSid(e.target.value ? Number(e.target.value) : '') }}><option value="">Choose…</option>
        {sessions.map(s => <option key={s.id} value={s.id}>#{s.id} {s.course_code} {s.section_label} ({s.status})</option>)}</Select></Field>
      <Button variant="secondary" onClick={load}>Refresh</Button>
      {session?.status === 'active' && <Field label="Reason for manual entries"><Input value={reason} onChange={e => setReason(e.target.value)} /></Field>}
    </div></Card>
    {!session && <div className="grid gap-4 lg:grid-cols-[1.25fr_1fr]"><Card><div className="flex items-start gap-4"><span className="rounded-xl border border-[#ebe4f2] bg-[#f7f3fa] p-3 text-[#795ba0]"><CalendarDays size={20}/></span><div><h2 className="text-base font-semibold tracking-tight text-[#2a2234]">Choose a session to begin</h2><p className="mt-2 max-w-xl text-sm leading-6 text-[#7b7380]">Select a session above to see its attendance records. Manual marking and camera scanning are available only for active sessions.</p><Link to="/sessions" className="mt-4 inline-flex items-center gap-2 text-sm font-semibold text-[#68439b] hover:underline">View sessions <ArrowUpRight size={15}/></Link></div></div></Card><Card><div className="text-[10px] font-semibold uppercase tracking-[.14em] text-[#94879e]">Important distinction</div><h2 className="mt-1 text-base font-semibold tracking-tight text-[#2a2234]">Real session records</h2><p className="mt-2 text-sm leading-6 text-[#7b7380]">This workspace handles real session attendance. The Live PAD Demo is separate and never writes attendance.</p></Card></div>}
    {session?.status === 'active' && <Card>
      <div className="mb-4"><h2 className="text-base font-semibold text-slate-900">Camera recognition for this session</h2>
        <p className="mt-1 text-sm text-slate-600">A scan is checked by the server. A record is created only after all recognition, validated PAD, calibration and session checks pass. This is separate from the preview-only Live PAD Demo.</p></div>
      <ModelBanner onStatus={setModelReady}/>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <div><video ref={cam.videoRef} className="aspect-video w-full rounded-xl bg-slate-950 object-contain" muted playsInline /><canvas ref={cam.canvasRef} className="hidden" />
          <div className="mt-3 flex flex-wrap items-end gap-2"><Field label="Camera"><Select disabled={cam.on || scanning} value={cam.deviceId} onChange={e => cam.setDeviceId(e.target.value)}><option value="">Default camera</option>{cam.devices.map(d => <option key={d.deviceId} value={d.deviceId}>{d.label || 'Camera'}</option>)}</Select></Field>
            {!cam.on ? <Button onClick={cam.start}>Start camera</Button> : <Button variant="secondary" disabled={scanning} onClick={cam.stop}>Stop camera</Button>}
            <Button disabled={!cam.on || !modelReady || scanning} onClick={scan}>{scanning ? 'Scanning…' : 'Scan frame'}</Button></div>
          {cam.error && <p role="alert" className="mt-3 text-sm text-red-700">{cam.error}</p>}
        </div>
        <div aria-live="polite" className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
          <h3 className="font-semibold text-slate-900">Server result</h3>
          {!scanResult ? <p className="mt-3 text-slate-600">No scan result yet.</p> : <dl className="mt-3 space-y-3">
            <div><dt className="text-slate-500">Face detection</dt><dd className="font-medium">{scanResult.face_count === 1 ? 'One face detected' : `${scanResult.face_count ?? 0} faces detected`}</dd></div>
            <div><dt className="text-slate-500">Identity recognition</dt><dd className="font-medium">{scanResult.status === 'recognized' ? 'Identity matched' : String(scanResult.status || 'unavailable').replace(/_/g, ' ')}</dd></div>
            <div><dt className="text-slate-500">PAD / liveness</dt><dd className="font-medium">{scanResult.liveness_status === 'LIVE' ? 'LIVE — validated' : String(scanResult.liveness_status || 'unavailable').replace(/_/g, ' ')}</dd></div>
            <div><dt className="text-slate-500">Attendance</dt><dd className="font-semibold">{scanResult.attendance?.created === true ? 'Recorded successfully' : 'Not recorded'}</dd>
              {scanResult.attendance?.created === false && <p className="mt-1 text-slate-600">{scanResult.attendance.reason} ({scanResult.attendance.reason_code})</p>}</div>
          </dl>}
        </div>
      </div>
    </Card>}
    {session && <Card><div className="mb-4 border-b border-[#f0edf4] pb-4"><h2 className="text-base font-semibold tracking-tight text-[#282136]">Attendance records</h2><p className="mt-1 text-xs text-[#787282]">Records shown are returned by the attendance service.</p></div><Table head={['Student', 'Status', 'Source', 'Score', 'Manual']}>
      {students.map(st => { const r = marked.get(st.id); return <tr key={st.id}>
        <td><span className="font-mono">{st.college_id}</span> {st.full_name}</td><td>{r ? <StatusBadge value={r.status} /> : <span className="text-slate-400">not recorded</span>}</td>
        <td>{r?.source || '—'}</td><td>{r?.match_score?.toFixed(3) ?? '—'}</td>
        <td>{!r && session.status === 'active' && <div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => mark(st.id, 'present')}>Present</Button><Button variant="ghost" onClick={() => mark(st.id, 'absent')}>Absent</Button></div>}</td></tr> })}
      {students.length === 0 && <Empty cols={5}>No active students in this section.</Empty>}
    </Table>{session.status !== 'active' && <p className="text-xs text-slate-500 mt-2">Manual entries are only possible while the session is active; use Corrections for completed sessions.</p>}</Card>}
  </>
}
