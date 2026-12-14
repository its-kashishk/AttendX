import { useEffect, useState } from 'react'
import { AttendanceAPI, errMsg } from '../services/api'
import { Card, Empty, Field, Input, NoticeBox, PageTitle, StatusBadge, Table } from '../components/ui'
import Filters, { FilterValue } from '../components/Filters'

const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)

export default function Daily() {
  const [date, setDate] = useState(today())
  const [f, setF] = useState<FilterValue>({})
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  useEffect(() => { AttendanceAPI.daily({ date, course_id: f.course_id, section_id: f.section_id }).then(r => { setData(r.data); setError('') }).catch(e => setError(errMsg(e))) }, [date, f])
  return <>
    <PageTitle title="Daily Attendance" subtitle="Records of sessions held on the selected day." />
    <Card><div className="flex flex-wrap gap-3 items-end"><Field label="Date"><Input type="date" value={date} onChange={e => setDate(e.target.value)} /></Field><Filters value={f} onChange={setF} show={['course', 'section']} /></div></Card>
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    {data && <Card><div className="text-sm mb-3">{data.total} record(s) · {data.present} present · {data.absent} absent</div>
      <Table head={['Session', 'Course', 'Section', 'Student', 'Status', 'Source', 'Marked at']}>
        {data.records.map((r: any) => <tr key={r.id}><td>{r.session_start}</td><td>{r.course_code}</td><td>{r.section}</td><td><span className="font-mono">{r.college_id}</span> {r.student_name}</td><td><StatusBadge value={r.status} /></td><td>{r.source}</td><td>{r.marked_at}</td></tr>)}
        {data.records.length === 0 && <Empty cols={7}>No records for this day.</Empty>}
      </Table></Card>}
  </>
}
