import { useEffect, useState } from 'react'
import { AttendanceAPI, errMsg } from '../services/api'
import { Card, Empty, Field, Input, NoticeBox, PageTitle, Select, Table, pct, SectionHeading } from '../components/ui'
import Filters, { FilterValue } from '../components/Filters'

export default function Monthly() {
  const now = new Date()
  const [month, setMonth] = useState(now.getMonth() + 1)
  const [year, setYear] = useState(now.getFullYear())
  const [f, setF] = useState<FilterValue>({})
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  useEffect(() => { AttendanceAPI.monthly({ month, year, course_id: f.course_id, section_id: f.section_id }).then(r => { setData(r.data); setError('') }).catch(e => setError(errMsg(e))) }, [month, year, f])
  return <>
    <PageTitle title="Monthly Attendance" subtitle="Per-student attendance over completed sessions of the selected month." />
    <Card><SectionHeading eyebrow="Refine results" title="Filters" description="Choose a reporting period and narrow the class scope." /><div className="flex flex-wrap items-end gap-4">
      <Field label="Month"><Select value={month} onChange={e => setMonth(Number(e.target.value))}>{[...Array(12)].map((_, i) => <option key={i} value={i + 1}>{new Date(2000, i).toLocaleString(undefined, { month: 'long' })}</option>)}</Select></Field>
      <Field label="Year"><Input type="number" className="w-28" value={year} onChange={e => setYear(Number(e.target.value))} /></Field>
      <Filters value={f} onChange={setF} show={['course', 'section']} /></div></Card>
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    {data && <Card><SectionHeading eyebrow="Results" title="Monthly records" description="Attendance across completed sessions in the selected month." /><Table head={['Student ID', 'Name', 'Attended', 'Eligible sessions', 'Attendance']}>
      {data.students.map((s: any) => <tr key={s.student_id}><td className="font-mono">{s.college_id}</td><td>{s.name}</td><td>{s.attended_sessions}</td><td>{s.eligible_sessions}</td><td>{pct(s.percentage)}</td></tr>)}
      {data.students.length === 0 && <Empty cols={5}>No students in scope.</Empty>}</Table></Card>}
  </>
}
