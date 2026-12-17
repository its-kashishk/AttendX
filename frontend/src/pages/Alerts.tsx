import { useEffect, useState } from 'react'
import { AttendanceAPI, errMsg } from '../services/api'
import { Card, Empty, Field, Input, NoticeBox, PageTitle, Table, SectionHeading } from '../components/ui'
import Filters, { FilterValue } from '../components/Filters'

export default function Alerts() {
  const [threshold, setThreshold] = useState<number | ''>('')
  const [f, setF] = useState<FilterValue>({})
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  useEffect(() => { AttendanceAPI.low({ threshold: threshold || undefined, course_id: f.course_id, section_id: f.section_id }).then(r => { setData(r.data); setError('') }).catch(e => setError(errMsg(e))) }, [threshold, f])
  return <>
    <PageTitle title="Low Attendance" subtitle="Students below the threshold (default comes from Settings). Students without completed sessions are not listed." />
    <Card><SectionHeading eyebrow="Refine results" title="Filters" description="Set the threshold and select the classes to review." /><div className="flex flex-wrap items-end gap-4"><Field label="Threshold %"><Input type="number" min={1} max={100} className="w-28" placeholder={data ? String(data.threshold) : ''} value={threshold} onChange={e => setThreshold(e.target.value ? Number(e.target.value) : '')} /></Field>
      <Filters value={f} onChange={setF} show={['course', 'section']} /></div></Card>
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    {data && <Card><SectionHeading eyebrow="Results" title="Students below threshold" description="Only students with eligible completed sessions are included." /><Table head={['Student ID', 'Name', 'Section', 'Attended / eligible', 'Attendance']}>
      {data.students.map((s: any) => <tr key={s.student_id}><td className="font-mono">{s.college_id}</td><td>{s.name}</td><td>{s.section}</td><td>{s.attended_sessions} / {s.eligible_sessions}</td><td className="text-red-700 font-medium">{s.percentage}%</td></tr>)}
      {data.students.length === 0 && <Empty cols={5}>No students below {data.threshold}%.</Empty>}</Table></Card>}
  </>
}
