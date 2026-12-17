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
    <Card><div className="mb-4 border-b border-[#f0edf3] pb-4"><h2 className="text-sm font-semibold text-[#292133]">Filter attendance records</h2><p className="mt-1 text-xs text-[#817988]">Choose a date and optional class filters.</p></div><div className="flex flex-wrap items-end gap-4"><Field label="Date"><Input type="date" value={date} onChange={e => setDate(e.target.value)} /></Field><Filters value={f} onChange={setF} show={['course', 'section']} /></div></Card>
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    {data && <Card><div className="mb-5 flex flex-wrap items-end justify-between gap-3 border-b border-[#f0edf3] pb-4"><div><h2 className="text-base font-semibold tracking-tight text-[#292133]">Attendance records</h2><p className="mt-1 text-xs text-[#817988]">Results for the selected date and filters</p></div><div className="flex flex-wrap gap-2 text-xs"><span className="rounded-md bg-[#f4f1f7] px-3 py-2 text-[#5f5669]">{data.total} records</span><span className="rounded-md bg-emerald-50 px-3 py-2 text-emerald-700">{data.present} present</span><span className="rounded-md bg-rose-50 px-3 py-2 text-rose-700">{data.absent} absent</span></div></div>
      <Table head={['Session', 'Course', 'Section', 'Student', 'Status', 'Source', 'Marked at']}>
        {data.records.map((r: any) => <tr key={r.id}><td>{r.session_start}</td><td>{r.course_code}</td><td>{r.section}</td><td><span className="font-mono">{r.college_id}</span> {r.student_name}</td><td><StatusBadge value={r.status} /></td><td>{r.source}</td><td>{r.marked_at}</td></tr>)}
        {data.records.length === 0 && <Empty cols={7}>No records for this day.</Empty>}
      </Table></Card>}
  </>
}
