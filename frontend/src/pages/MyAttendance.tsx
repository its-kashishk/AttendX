import { useEffect, useState } from 'react'
import { useAuth } from '../contexts/AuthContext'
import { StudentAPI, errMsg } from '../services/api'
import { Card, Empty, NoticeBox, PageTitle, StatusBadge, Table, dt, pct, SectionHeading } from '../components/ui'

export default function MyAttendance() {
  const { user } = useAuth()
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!user?.student_id) { setError('Your account is not linked to a student record. Contact the administrator.'); return }
    StudentAPI.attendance(user.student_id).then(r => setData(r.data)).catch(e => setError(errMsg(e)))
  }, [user])
  return <>
    <PageTitle title="My Attendance" />
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    {data && <>
      <Card className="border-l-4 border-l-[#7957ac]"><SectionHeading eyebrow="Your attendance" title="Overall attendance" description="Based on completed sessions in your section." /><div className="text-sm text-slate-500">Attendance percentage</div><div className="text-3xl font-semibold tracking-tight">{pct(data.summary.percentage)}</div>
        <div className="text-xs text-slate-500">{data.summary.attended_sessions} of {data.summary.eligible_sessions} completed sessions of your section</div></Card>
      <Card><SectionHeading eyebrow="Your records" title="Attendance history" description="Your recorded attendance across sessions." /><Table head={['Session date', 'Course', 'Status', 'Source', 'Recorded']}>
        {data.records.map((r: any) => <tr key={r.id}><td>{dt(r.session_start)}</td><td>{r.course_code} — {r.course_name}</td><td><StatusBadge value={r.status} /></td><td>{r.source}</td><td>{dt(r.timestamp)}</td></tr>)}
        {data.records.length === 0 && <Empty cols={5}>No attendance records yet.</Empty>}
      </Table></Card></>}
  </>
}
