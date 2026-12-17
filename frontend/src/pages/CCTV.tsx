import { useEffect, useState } from 'react'
import { CCTVAPI, SessionAPI, StudentAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Field, Input, NoticeBox, Notice, PageTitle, Select, StatusBadge, Table, dt, SectionHeading } from '../components/ui'
import ModelBanner from '../components/ModelBanner'

const OUTCOMES = ['PRESENT_OBSERVED', 'NOT_OBSERVED', 'INCONCLUSIVE', 'CAMERA_UNAVAILABLE']

export default function CCTV() {
  const [sessions, setSessions] = useState<any[]>([])
  const [sid, setSid] = useState<number | ''>('')
  const [cps, setCps] = useState<any[]>([])
  const [obs, setObs] = useState<any[]>([])
  const [sugs, setSugs] = useState<any[]>([])
  const [students, setStudents] = useState<any[]>([])
  const [o, setO] = useState({ checkpoint: '', student: '', outcome: 'PRESENT_OBSERVED', reason: '' })
  const [file, setFile] = useState<File | null>(null)
  const [ready, setReady] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<Notice>(null)
  const session = sessions.find(s => s.id === sid)
  useEffect(() => { SessionAPI.list().then(r => setSessions(r.data.filter((s: any) => s.attendance_mode === 'cctv' && s.status !== 'cancelled'))) }, [])
  const load = () => {
    if (!sid || !session) return
    CCTVAPI.checkpoints(sid).then(r => setCps(r.data)); CCTVAPI.observations(sid).then(r => setObs(r.data)); CCTVAPI.suggestions(sid).then(r => setSugs(r.data))
    StudentAPI.list({ section_id: session.section_id, status: 'active' }).then(r => setStudents(r.data))
  }
  useEffect(load, [sid, sessions])
  const run = async (fn: () => Promise<any>, ok: string) => { setBusy(true); try { await fn(); setNotice({ kind: 'ok', text: ok }); load() } catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) } finally { setBusy(false) } }
  const name = (id: number) => { const s = students.find(x => x.id === id); return s ? `${s.college_id} ${s.full_name}` : `#${id}` }
  return <>
    <PageTitle title="CCTV Checkpoint Attendance" subtitle="Separate from webcam attendance. Checkpoints produce suggestions only; faculty approval writes final records." />
    <ModelBanner onStatus={setReady} />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <Card><SectionHeading eyebrow="Checkpoint workflow" title="Select a CCTV session" description="Checkpoint suggestions require faculty review before attendance is written." /><div className="flex flex-wrap items-end gap-4">
      <Field label="CCTV-mode session"><Select value={sid} onChange={e => setSid(e.target.value ? Number(e.target.value) : '')}><option value="">Choose…</option>
        {sessions.map(s => <option key={s.id} value={s.id}>#{s.id} {s.course_code} {s.section_label} ({s.status})</option>)}</Select></Field>
      {session && cps.length === 0 && <Button disabled={busy} onClick={() => run(() => CCTVAPI.schedule(Number(sid)), 'Checkpoints scheduled.')}>Schedule checkpoints</Button>}
      {session && <Button variant="secondary" disabled={busy} onClick={() => run(() => CCTVAPI.aggregate(Number(sid)), 'Suggestions updated (reviewed ones are never changed).')}>Build suggestions</Button>}
    </div>
      {session && <p className="text-xs text-slate-500 mt-2">Policy {session.policy_version}: offsets {session.checkpoint_offsets} min, {session.checkpoint_window_seconds}s windows, ≥{session.min_positive_checkpoints} positive of all valid checkpoints → PRESENT suggestion. Prototype rule pending institutional approval.</p>}
      {sessions.length === 0 && <p className="text-sm text-slate-500 mt-2">No CCTV-mode sessions. Create one in Sessions with mode “CCTV checkpoints”.</p>}</Card>
    {session && <>
      <Card><div className="mb-3 text-base font-semibold tracking-tight text-slate-900">Checkpoints</div><Table head={['#', 'Window', 'Status', 'Observations', '']}>
        {cps.map(c => <tr key={c.id}><td>CP{c.checkpoint_index + 1}</td><td>{dt(c.window_start)} – {new Date(c.window_end + 'Z').toLocaleTimeString()}</td><td><StatusBadge value={c.status} />{c.status_reason && <div className="text-xs text-slate-500">{c.status_reason}</div>}</td>
          <td>{obs.filter(x => x.checkpoint_id === c.id).length}</td>
          <td>{c.status === 'pending' && <Button variant="ghost" onClick={() => { const r = window.prompt('Why was the camera unavailable?'); if (r) run(() => CCTVAPI.setCheckpointStatus(Number(sid), c.id, 'camera_unavailable', r), 'Checkpoint marked camera-unavailable.') }}>Camera unavailable</Button>}</td></tr>)}
        {cps.length === 0 && <Empty cols={5}>Not scheduled yet.</Empty>}</Table></Card>
      <div className="grid lg:grid-cols-2 gap-6">
        <Card><div className="mb-3 text-base font-semibold tracking-tight text-slate-900">Process recorded video (replay mode)</div>
          <p className="text-xs text-slate-500 mb-2">Video time 0 is treated as lecture start. Use consented recordings or authorised footage only. The file is deleted after processing.</p>
          <input type="file" accept="video/*" onChange={e => setFile(e.target.files?.[0] || null)} className="text-sm" />
          <Button className="mt-2" disabled={!file || !ready || busy} onClick={() => file && run(() => CCTVAPI.uploadVideo(Number(sid), file), 'Video processed.')}>{busy ? 'Processing…' : 'Process video'}</Button></Card>
        <Card><div className="mb-3 text-base font-semibold tracking-tight text-slate-900">Record an observation manually</div>
          <div className="grid grid-cols-2 gap-2">
            <Select value={o.checkpoint} onChange={e => setO({ ...o, checkpoint: e.target.value })}><option value="">Checkpoint…</option>{cps.map(c => <option key={c.id} value={c.id}>CP{c.checkpoint_index + 1}</option>)}</Select>
            <Select value={o.student} onChange={e => setO({ ...o, student: e.target.value })}><option value="">Student…</option>{students.map(s => <option key={s.id} value={s.id}>{s.college_id} {s.full_name}</option>)}</Select>
            <Select value={o.outcome} onChange={e => setO({ ...o, outcome: e.target.value })}>{OUTCOMES.map(x => <option key={x}>{x}</option>)}</Select>
            <Input placeholder="Reason / note" value={o.reason} onChange={e => setO({ ...o, reason: e.target.value })} /></div>
          <Button className="mt-2" variant="secondary" disabled={!o.checkpoint || !o.student} onClick={() => run(() => CCTVAPI.observe(Number(sid), Number(o.checkpoint), { student_id: Number(o.student), outcome: o.outcome, reason: o.reason || undefined }), 'Observation recorded.')}>Record</Button></Card>
      </div>
      <Card><div className="mb-3 text-base font-semibold tracking-tight text-slate-900">Suggestions</div><Table head={['Student', 'Observed', 'Inconclusive', 'Camera unavailable', 'Suggestion', 'Review']}>
        {sugs.map(s => <tr key={s.id}><td>{s.college_id} {s.student_name}</td><td>{s.positive_checkpoints}/{s.required_checkpoints} ({s.total_valid_checkpoints} valid)</td><td>{s.inconclusive_checkpoints}</td><td>{s.camera_unavailable_checkpoints}</td>
          <td><StatusBadge value={s.suggested_outcome} /><div className="text-xs text-slate-500">{s.explanation}</div></td><td><StatusBadge value={s.review_status} /></td></tr>)}
        {sugs.length === 0 && <Empty cols={6}>No suggestions yet. Build suggestions after checkpoints have observations.</Empty>}</Table></Card>
    </>}
  </>
}
