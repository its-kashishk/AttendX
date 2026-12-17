import { useEffect, useState } from 'react'
import { useAuth } from '../contexts/AuthContext'
import { AssignmentAPI, SessionAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Field, Input, NoticeBox, Notice, PageTitle, Select, StatusBadge, Table, dt } from '../components/ui'

const localInput = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)

export default function Sessions() {
  const { user } = useAuth()
  const [list, setList] = useState<any[]>([])
  const [assignments, setAssignments] = useState<any[]>([])
  const [status, setStatus] = useState('')
  const [notice, setNotice] = useState<Notice>(null)
  const now = new Date()
  const [form, setForm] = useState({ assignment: '', start: localInput(now), minutes: 40, mode: 'webcam', offsets: '0,10,20,30', window: 30, minPos: 2 })
  const load = () => SessionAPI.list({ status: status || undefined }).then(r => setList(r.data)).catch(e => setNotice({ kind: 'error', text: errMsg(e) }))
  useEffect(() => { AssignmentAPI.list().then(r => setAssignments(r.data)).catch(() => { }) }, [])
  useEffect(() => { load() }, [status])
  const create = async (e: React.FormEvent) => {
    e.preventDefault()
    const a = assignments.find(x => String(x.id) === form.assignment)
    if (!a) { setNotice({ kind: 'error', text: 'Choose a class.' }); return }
    const start = new Date(form.start)
    try {
      await SessionAPI.create({
        course_id: a.course_id, section_id: a.section_id, faculty_id: user?.role === 'admin' ? a.faculty_id : undefined,
        start_time: start.toISOString(), end_time: new Date(start.getTime() + form.minutes * 60000).toISOString(),
        attendance_mode: form.mode, checkpoint_offsets: form.offsets, checkpoint_window_seconds: form.window, min_positive_checkpoints: form.minPos,
      })
      setNotice({ kind: 'ok', text: 'Session scheduled.' }); load()
    } catch (ex) { setNotice({ kind: 'error', text: errMsg(ex) }) }
  }
  const act = async (fn: () => Promise<any>, ok: string) => { try { await fn(); setNotice({ kind: 'ok', text: ok }); load() } catch (ex) { setNotice({ kind: 'error', text: errMsg(ex) }) } }
  const cancel = (s: any) => { const r = window.prompt('Reason for cancelling this session:'); if (r) act(() => SessionAPI.cancel(s.id, r), 'Session cancelled.') }
  const mine = (s: any) => user?.role === 'admin' || s.faculty_id === user?.id
  return <>
    <PageTitle title="Sessions" subtitle="Scheduled → Active → Completed. Completed or cancelled sessions cannot be restarted." />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <Card><div className="mb-5 border-b border-[#f0edf4] pb-4"><div className="text-base font-semibold tracking-tight text-[#282136]">Schedule a session</div><p className="mt-1 text-xs leading-5 text-[#787282]">Choose an assigned class and configure its attendance session.</p></div>
      {assignments.length === 0 ? <div className="text-sm text-slate-500">{user?.role === 'admin' ? 'Create a faculty assignment in Administration first.' : 'You are not assigned to any course/section yet. Ask an administrator.'}</div> :
        <form onSubmit={create} className="grid md:grid-cols-4 gap-3 items-end">
          <Field label="Class" className="md:col-span-2"><Select required className="w-full" value={form.assignment} onChange={e => setForm({ ...form, assignment: e.target.value })}>
            <option value="">Choose…</option>{assignments.map(a => <option key={a.id} value={a.id}>{a.course_code} · {a.section_label}{user?.role === 'admin' ? ` · ${a.faculty_name}` : ''}</option>)}</Select></Field>
          <Field label="Start"><Input type="datetime-local" required value={form.start} onChange={e => setForm({ ...form, start: e.target.value })} /></Field>
          <Field label="Duration (minutes)"><Input type="number" min={10} max={480} value={form.minutes} onChange={e => setForm({ ...form, minutes: Number(e.target.value) })} /></Field>
          <Field label="Mode"><Select className="w-full" value={form.mode} onChange={e => setForm({ ...form, mode: e.target.value })}><option value="webcam">Webcam</option><option value="cctv">CCTV checkpoints</option><option value="manual">Manual</option></Select></Field>
          {form.mode === 'cctv' && <>
            <Field label="Checkpoint offsets (min)"><Input value={form.offsets} onChange={e => setForm({ ...form, offsets: e.target.value })} /></Field>
            <Field label="Window (seconds)"><Input type="number" min={10} max={300} value={form.window} onChange={e => setForm({ ...form, window: Number(e.target.value) })} /></Field>
            <Field label="Min. positive checkpoints"><Input type="number" min={1} max={8} value={form.minPos} onChange={e => setForm({ ...form, minPos: Number(e.target.value) })} /></Field></>}
          <Button type="submit">Schedule</Button>
        </form>}
      {form.mode === 'cctv' && <p className="text-xs text-amber-700 mt-2">The 2-of-4 checkpoint rule is a prototype policy pending institutional approval.</p>}
    </Card>
    <Card>
      <div className="mb-5 border-b border-[#f0edf4] pb-4"><h2 className="text-base font-semibold tracking-tight text-[#282136]">Session records</h2><p className="mt-1 text-xs leading-5 text-[#787282]">View and manage sessions available to your account.</p></div>
      <div className="flex gap-3 items-end mb-3"><Field label="Status"><Select value={status} onChange={e => setStatus(e.target.value)}><option value="">All</option>{['scheduled', 'active', 'completed', 'cancelled'].map(s => <option key={s}>{s}</option>)}</Select></Field></div>
      <Table head={['#', 'Course', 'Section', 'Planned start', 'Mode', 'Status', 'Actions']}>
        {list.map(s => <tr key={s.id}><td>{s.id}</td><td>{s.course_code}</td><td>{s.section_label}</td><td>{dt(s.start_time)}</td><td>{s.attendance_mode}</td>
          <td><StatusBadge value={s.status} />{s.cancel_reason && <div className="text-xs text-slate-500">{s.cancel_reason}</div>}</td>
          <td className="flex gap-2 flex-wrap">{mine(s) && s.status === 'scheduled' && <Button onClick={() => act(() => SessionAPI.start(s.id), 'Session started.')}>Start</Button>}
            {mine(s) && s.status === 'active' && <Button variant="secondary" onClick={() => { if (window.confirm('End this session? It cannot be restarted.')) act(() => SessionAPI.end(s.id), 'Session completed.') }}>End</Button>}
            {mine(s) && ['scheduled', 'active'].includes(s.status) && <Button variant="ghost" onClick={() => cancel(s)}>Cancel</Button>}</td></tr>)}
        {list.length === 0 && <Empty cols={7}>No sessions.</Empty>}
      </Table></Card>
  </>
}
