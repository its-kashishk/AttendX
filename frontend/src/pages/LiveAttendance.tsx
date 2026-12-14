import { useEffect, useState } from 'react'
import { AttendanceAPI, SessionAPI, StudentAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Field, Input, NoticeBox, Notice, PageTitle, Select, StatusBadge, Table } from '../components/ui'

/** Attendance of one session, with the manual-attendance alternative for active sessions. */
export default function LiveAttendance() {
  const [sessions, setSessions] = useState<any[]>([])
  const [sid, setSid] = useState<number | ''>('')
  const [rows, setRows] = useState<any[]>([])
  const [students, setStudents] = useState<any[]>([])
  const [reason, setReason] = useState('Manual roll call')
  const [notice, setNotice] = useState<Notice>(null)
  const session = sessions.find(s => s.id === sid)
  useEffect(() => { SessionAPI.list().then(r => { setSessions(r.data); const a = r.data.find((s: any) => s.status === 'active'); if (a) setSid(a.id) }) }, [])
  const load = () => {
    if (!sid || !session) { setRows([]); return }
    AttendanceAPI.list({ session_id: sid }).then(r => setRows(r.data))
    StudentAPI.list({ section_id: session.section_id, status: 'active' }).then(r => setStudents(r.data))
  }
  useEffect(load, [sid, sessions])
  const mark = async (studentId: number, status: string) => {
    try { await AttendanceAPI.manual({ session_id: sid, student_id: studentId, status, reason }); load() } catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) }
  }
  const marked = new Map(rows.map(r => [r.student_id, r]))
  return <>
    <PageTitle title="Session Attendance" subtitle="Real attendance records for a session. Manual marking writes to the real DB and requires an active session (this is separate from the PAD demo preview, which never writes attendance)." />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <Card><div className="flex flex-wrap gap-3 items-end">
      <Field label="Session"><Select value={sid} onChange={e => setSid(e.target.value ? Number(e.target.value) : '')}><option value="">Choose…</option>
        {sessions.map(s => <option key={s.id} value={s.id}>#{s.id} {s.course_code} {s.section_label} ({s.status})</option>)}</Select></Field>
      <Button variant="secondary" onClick={load}>Refresh</Button>
      {session?.status === 'active' && <Field label="Reason for manual entries"><Input value={reason} onChange={e => setReason(e.target.value)} /></Field>}
    </div></Card>
    {session && <Card><Table head={['Student', 'Status', 'Source', 'Score', 'Manual']}>
      {students.map(st => { const r = marked.get(st.id); return <tr key={st.id}>
        <td><span className="font-mono">{st.college_id}</span> {st.full_name}</td><td>{r ? <StatusBadge value={r.status} /> : <span className="text-slate-400">not recorded</span>}</td>
        <td>{r?.source || '—'}</td><td>{r?.match_score?.toFixed(3) ?? '—'}</td>
        <td>{!r && session.status === 'active' && <div className="flex gap-2"><Button variant="secondary" onClick={() => mark(st.id, 'present')}>Present</Button><Button variant="ghost" onClick={() => mark(st.id, 'absent')}>Absent</Button></div>}</td></tr> })}
      {students.length === 0 && <Empty cols={5}>No active students in this section.</Empty>}
    </Table>{session.status !== 'active' && <p className="text-xs text-slate-500 mt-2">Manual entries are only possible while the session is active; use Corrections for completed sessions.</p>}</Card>}
  </>
}
