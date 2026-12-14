import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { SectionAPI, StudentAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Field, Input, NoticeBox, Notice, PageTitle, Select, StatusBadge, Table } from '../components/ui'

const blank = { college_id: '', full_name: '', branch: '', semester: '', section: '', email: '' }

export default function Students() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const [list, setList] = useState<any[]>([])
  const [sections, setSections] = useState<any[]>([])
  const [q, setQ] = useState('')
  const [sectionId, setSectionId] = useState('')
  const [status, setStatus] = useState('active')
  const [form, setForm] = useState({ ...blank })
  const [notice, setNotice] = useState<Notice>(null)
  const [loading, setLoading] = useState(true)
  const load = () => {
    setLoading(true)
    StudentAPI.list({ q: q || undefined, section_id: sectionId || undefined, status: status || undefined })
      .then(r => setList(r.data)).catch(e => setNotice({ kind: 'error', text: errMsg(e) })).finally(() => setLoading(false))
  }
  useEffect(() => { SectionAPI.list().then(r => setSections(r.data)).catch(() => { }) }, [])
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t) }, [q, sectionId, status])
  const create = async (e: React.FormEvent) => {
    e.preventDefault()
    try { await StudentAPI.create({ ...form, email: form.email || null }); setForm({ ...blank }); setNotice({ kind: 'ok', text: 'Student created.' }); load(); SectionAPI.list().then(r => setSections(r.data)) }
    catch (ex) { setNotice({ kind: 'error', text: errMsg(ex) }) }
  }
  const toggle = async (s: any) => {
    const deactivate = s.enrollment_status === 'active'
    if (deactivate && !window.confirm(`Deactivate ${s.full_name}? They will be excluded from recognition and new attendance.`)) return
    try { await (deactivate ? StudentAPI.deactivate(s.id) : StudentAPI.reactivate(s.id)); load() } catch (ex) { setNotice({ kind: 'error', text: errMsg(ex) }) }
  }
  const set = (k: string) => (e: any) => setForm({ ...form, [k]: e.target.value })
  return <>
    <PageTitle title="Students" subtitle={isAdmin ? 'All students' : 'Students in the sections you are assigned to'} />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    {isAdmin && <Card><div className="font-semibold mb-3">Add student</div>
      <form onSubmit={create} className="grid grid-cols-2 md:grid-cols-6 gap-3 items-end">
        <Field label="College ID"><Input required value={form.college_id} onChange={set('college_id')} /></Field>
        <Field label="Full name"><Input required value={form.full_name} onChange={set('full_name')} /></Field>
        <Field label="Branch"><Input required value={form.branch} onChange={set('branch')} placeholder="CSE" /></Field>
        <Field label="Semester"><Input required value={form.semester} onChange={set('semester')} placeholder="5" /></Field>
        <Field label="Section"><Input required value={form.section} onChange={set('section')} placeholder="A" /></Field>
        <Field label="Email (optional)"><Input type="email" value={form.email} onChange={set('email')} /></Field>
        <Button type="submit" className="md:col-start-6">Add student</Button>
      </form></Card>}
    <Card>
      <div className="flex flex-wrap gap-3 items-end mb-4">
        <Field label="Search"><Input placeholder="Name or college ID" value={q} onChange={e => setQ(e.target.value)} /></Field>
        <Field label="Section"><Select value={sectionId} onChange={e => setSectionId(e.target.value)}><option value="">All</option>{sections.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</Select></Field>
        <Field label="Status"><Select value={status} onChange={e => setStatus(e.target.value)}><option value="">All</option><option value="active">Active</option><option value="inactive">Inactive</option></Select></Field>
      </div>
      <Table head={['College ID', 'Name', 'Branch / Sem / Section', 'Face enrolled', 'Status', '']}>
        {list.map(s => <tr key={s.id}>
          <td className="font-mono">{s.college_id}</td><td><Link className="text-indigo-600 hover:underline" to={`/students/${s.id}`}>{s.full_name}</Link></td>
          <td>{s.branch} / {s.semester} / {s.section}</td><td>{s.face_enrolled ? 'Yes' : 'No'}</td><td><StatusBadge value={s.enrollment_status} /></td>
          <td className="text-right">{isAdmin && <Button variant="secondary" onClick={() => toggle(s)}>{s.enrollment_status === 'active' ? 'Deactivate' : 'Reactivate'}</Button>}</td></tr>)}
        {!loading && list.length === 0 && <Empty cols={6}>No students match these filters.</Empty>}
        {loading && <Empty cols={6}>Loading…</Empty>}
      </Table>
    </Card>
  </>
}
