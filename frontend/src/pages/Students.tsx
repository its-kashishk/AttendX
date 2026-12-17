import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Users, Camera, UserCheck } from 'lucide-react'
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
  const [showCreate, setShowCreate] = useState(false)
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
    <PageTitle title="Students" subtitle={isAdmin ? 'Manage student records and face-enrollment status.' : 'Students in the sections you are assigned to'} actions={isAdmin ? <Button type="button" onClick={() => setShowCreate(v => !v)} aria-expanded={showCreate}><Plus size={16}/>{showCreate ? 'Close form' : 'Add student'}</Button> : undefined} />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <div className={`grid min-w-0 grid-cols-[minmax(0,1fr)] items-start gap-5 ${isAdmin && showCreate ? 'xl:grid-cols-[minmax(270px,0.8fr)_minmax(0,2fr)]' : 'grid-cols-1'}`}>
    {isAdmin && showCreate && <Card><div className="mb-5 border-b border-[#f0edf4] pb-4"><div className="text-base font-semibold tracking-tight text-[#282136]">Add student</div><p className="mt-1 text-xs leading-5 text-[#787282]">Create a student record for your institution. Face enrollment is managed separately.</p></div>
      <form onSubmit={create} className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
        <Field label="College ID"><Input required value={form.college_id} onChange={set('college_id')} /></Field>
        <Field label="Full name"><Input required value={form.full_name} onChange={set('full_name')} /></Field>
        <Field label="Branch"><Input required value={form.branch} onChange={set('branch')} placeholder="CSE" /></Field>
        <Field label="Semester"><Input required value={form.semester} onChange={set('semester')} placeholder="5" /></Field>
        <Field label="Section"><Input required value={form.section} onChange={set('section')} placeholder="A" /></Field>
        <Field label="Email (optional)"><Input type="email" value={form.email} onChange={set('email')} /></Field>
        <Button type="submit" className="w-full sm:col-span-2 xl:col-span-1 2xl:col-span-2">Add student</Button>
      </form></Card>}
    <Card>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3 border-b border-[#f0edf4] pb-4"><div><h2 className="text-base font-semibold tracking-tight text-[#282136]">Student directory</h2><p className="mt-1 text-xs leading-5 text-[#787282]">Search and manage student records within your access.</p></div><span className="rounded-md bg-[#f5f2f8] px-2.5 py-1.5 text-xs font-medium text-[#766985]">{loading ? 'Loading…' : `${list.length} shown`}</span></div>
      <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-3">{[{label:'Records shown',value:list.length,icon:Users},{label:'Active in results',value:list.filter(x => x.enrollment_status === 'active').length,icon:UserCheck},{label:'Face enrolled in results',value:list.filter(x => x.face_enrolled).length,icon:Camera}].map(({label,value,icon:Icon})=><div key={label} className="flex items-center gap-3 rounded-xl border border-[#eee8f8] bg-[#faf8ff] px-4 py-3"><span className="rounded-lg bg-[#eee7ff] p-2 text-[#6D28D9]"><Icon size={16}/></span><span><span className="block text-[11px] text-[#887c96]">{label}</span><span className="mt-1 block text-lg font-semibold leading-none tabular-nums text-[#2a2038]">{loading ? '—' : value}</span></span></div>)}</div>
      <div className="flex flex-wrap gap-3 items-end mb-4">
        <Field label="Search"><Input placeholder="Name or college ID" value={q} onChange={e => setQ(e.target.value)} /></Field>
        <Field label="Section"><Select value={sectionId} onChange={e => setSectionId(e.target.value)}><option value="">All</option>{sections.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</Select></Field>
        <Field label="Status"><Select value={status} onChange={e => setStatus(e.target.value)}><option value="">All</option><option value="active">Active</option><option value="inactive">Inactive</option></Select></Field>
      </div>
      <Table head={['College ID', 'Name', 'Branch / Sem / Section', 'Face enrolled', 'Status', '']}>
        {list.map(s => <tr key={s.id}>
          <td className="font-mono text-xs text-[#746b80]">{s.college_id}</td><td><Link className="inline-flex min-w-0 items-center gap-2.5 text-[#4C1D95] hover:underline" to={`/students/${s.id}`}><span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#EDE9FE] text-[11px] font-semibold text-[#6D28D9]">{String(s.full_name || '').trim().split(/\s+/).slice(0, 2).map((part: string) => part[0]).join('').toUpperCase()}</span><span className="font-medium">{s.full_name}</span></Link></td>
          <td>{s.branch} / {s.semester} / {s.section}</td><td>{s.face_enrolled ? 'Yes' : 'No'}</td><td><StatusBadge value={s.enrollment_status} /></td>
          <td className="text-right">{isAdmin && <Button variant="secondary" onClick={() => toggle(s)}>{s.enrollment_status === 'active' ? 'Deactivate' : 'Reactivate'}</Button>}</td></tr>)}
        {!loading && list.length === 0 && <Empty cols={6}>No students match these filters.</Empty>}
        {loading && <Empty cols={6}>Loading…</Empty>}
      </Table>
    </Card>
    </div>
  </>
}
