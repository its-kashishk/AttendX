import { useEffect, useState } from 'react'
import { AttendanceAPI, errMsg } from '../services/api'
import { Card, Empty, NoticeBox, PageTitle, Table, pct, SectionHeading } from '../components/ui'
import Filters, { FilterValue } from '../components/Filters'

export default function Percentage() {
  const [f, setF] = useState<FilterValue>({})
  const [list, setList] = useState<any[]>([])
  const [error, setError] = useState('')
  useEffect(() => { AttendanceAPI.percentages({ course_id: f.course_id, section_id: f.section_id }).then(r => { setList(r.data); setError('') }).catch(e => setError(errMsg(e))) }, [f])
  return <>
    <PageTitle title="Attendance Percentage" subtitle="Attended ÷ completed sessions of the student's own section (cancelled, scheduled and active sessions excluded)." />
    <Card><SectionHeading eyebrow="Refine results" title="Filters" description="Select a course or section to narrow the results." /><Filters value={f} onChange={setF} show={['course', 'section']} /></Card>
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    <Card><SectionHeading eyebrow="Results" title="Student attendance" description="Percentages reflect completed sessions only." /><Table head={['Student ID', 'Name', 'Section', 'Attended / eligible', 'Attendance']}>
      {list.map(s => <tr key={s.student_id}><td className="font-mono">{s.college_id}</td><td>{s.name}</td><td>{s.section}</td><td>{s.attended_sessions} / {s.eligible_sessions}</td><td>{pct(s.percentage)}</td></tr>)}
      {list.length === 0 && <Empty cols={5}>No students in scope.</Empty>}</Table>
      <p className="text-xs text-slate-500 mt-2">“—” means the student has no completed sessions yet, so no percentage can be calculated.</p></Card>
  </>
}
