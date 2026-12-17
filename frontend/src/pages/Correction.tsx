import { useEffect, useState } from 'react'
import { AttendanceAPI, SessionAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Field, Input, NoticeBox, Notice, PageTitle, Select, StatusBadge, Table, SectionHeading } from '../components/ui'

export default function Correction() {
  const [sessions, setSessions] = useState<any[]>([])
  const [sid, setSid] = useState<number | ''>('')
  const [rows, setRows] = useState<any[]>([])
  const [reason, setReason] = useState('')
  const [notice, setNotice] = useState<Notice>(null)
  useEffect(() => { SessionAPI.list().then(r => setSessions(r.data.filter((s: any) => s.status !== 'cancelled'))) }, [])
  const load = () => { if (sid) AttendanceAPI.list({ session_id: sid }).then(r => setRows(r.data)); else setRows([]) }
  useEffect(load, [sid])
  const flip = async (r: any) => {
    const next = r.status === 'present' ? 'absent' : 'present'
    if (reason.trim().length < 5) return setNotice({ kind: 'error', text: 'Enter a reason (at least 5 characters) first.' })
    if (!window.confirm(`Change ${r.student_name} from ${r.status} to ${next}?`)) return
    try { await AttendanceAPI.correct({ attendance_id: r.id, new_status: next, reason }); setNotice({ kind: 'ok', text: 'Corrected and recorded in the audit log.' }); load() }
    catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) }
  }
  return <>
    <PageTitle title="Attendance Corrections" subtitle="Only the session owner or an administrator can correct a record. Every change needs a reason and is audited." />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <Card><SectionHeading eyebrow="Correction setup" title="Select a record set" description="Every correction requires a reason and is audited." /><div className="flex flex-wrap items-end gap-4">
      <Field label="Session"><Select value={sid} onChange={e => setSid(e.target.value ? Number(e.target.value) : '')}><option value="">Choose…</option>{sessions.map(s => <option key={s.id} value={s.id}>#{s.id} {s.course_code} {s.section_label} ({s.status})</option>)}</Select></Field>
      <Field label="Reason for correction" className="flex-1 min-w-64"><Input value={reason} onChange={e => setReason(e.target.value)} placeholder="e.g. student present but not recognized" /></Field></div></Card>
    {sid !== '' && <Card><SectionHeading eyebrow="Attendance" title="Session records" description="Choose an existing record to correct." /><Table head={['Student', 'Status', 'Source', 'Marked at', '']}>
      {rows.map(r => <tr key={r.id}><td><span className="font-mono">{r.college_id}</span> {r.student_name}</td><td><StatusBadge value={r.status} /></td><td>{r.source}</td><td>{r.marked_at}</td>
        <td><Button variant="secondary" onClick={() => flip(r)}>Change to {r.status === 'present' ? 'absent' : 'present'}</Button></td></tr>)}
      {rows.length === 0 && <Empty cols={5}>No records in this session.</Empty>}</Table></Card>}
  </>
}
