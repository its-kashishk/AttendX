import { useEffect, useState } from 'react'
import { AttendanceAPI, ReportAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Field, NoticeBox, Notice, PageTitle, Select, StatusBadge, Table } from '../components/ui'
import Filters, { FilterValue } from '../components/Filters'

export default function Reports() {
  const [f, setF] = useState<FilterValue>({})
  const [status, setStatus] = useState('')
  const [preview, setPreview] = useState<any[]>([])
  const [notice, setNotice] = useState<Notice>(null)
  const [busy, setBusy] = useState('')
  const params = { ...f, status: status || undefined }
  useEffect(() => { AttendanceAPI.list({ ...params, limit: 50 }).then(r => setPreview(r.data)).catch(e => setNotice({ kind: 'error', text: errMsg(e) })) }, [f, status])
  const get = async (fmt: 'csv' | 'xlsx' | 'pdf') => {
    setBusy(fmt)
    try { await ReportAPI.attendance(fmt, params); setNotice({ kind: 'ok', text: `${fmt.toUpperCase()} downloaded.` }) }
    catch (e: any) { setNotice({ kind: 'error', text: e?.response?.data instanceof Blob ? 'Export failed: ' + (await e.response.data.text()) : errMsg(e) }) } finally { setBusy('') }
  }
  return <>
    <PageTitle title="Reports & Exports" subtitle="Exports contain every record matching the filters (only classes you can access), with report metadata." />
    <Card><div className="flex flex-wrap gap-3 items-end"><Filters value={f} onChange={setF} show={['course', 'section', 'session', 'dates']} />
      <Field label="Status"><Select value={status} onChange={e => setStatus(e.target.value)}><option value="">All</option><option value="present">Present</option><option value="absent">Absent</option></Select></Field></div>
      <div className="flex gap-2 mt-4">{(['csv', 'xlsx', 'pdf'] as const).map(x => <Button key={x} variant="secondary" disabled={!!busy} onClick={() => get(x)}>{busy === x ? 'Preparing…' : `Download ${x === 'xlsx' ? 'Excel' : x.toUpperCase()}`}</Button>)}</div></Card>
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <Card><div className="font-semibold mb-2">Preview (first 50 rows)</div>
      <Table head={['Date', 'Course', 'Section', 'Student', 'Status', 'Source']}>
        {preview.map(r => <tr key={r.id}><td>{r.date}</td><td>{r.course_code}</td><td>{r.section}</td><td><span className="font-mono">{r.college_id}</span> {r.student_name}</td><td><StatusBadge value={r.status} /></td><td>{r.source}</td></tr>)}
        {preview.length === 0 && <Empty cols={6}>No records match.</Empty>}</Table></Card>
  </>
}
