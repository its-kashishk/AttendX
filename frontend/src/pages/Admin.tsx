import { useEffect, useState } from 'react'
import { useAuth } from '../contexts/AuthContext'
import { AssignmentAPI, CourseAPI, SectionAPI, StudentAPI, UserAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Field, Input, NoticeBox, Notice, PageTitle, Select, StatusBadge, Table, SectionHeading } from '../components/ui'

export default function Admin() {
  const { user: me } = useAuth()
  const [tab, setTab] = useState<'users' | 'courses' | 'assignments'>('users')
  const [users, setUsers] = useState<any[]>([])
  const [courses, setCourses] = useState<any[]>([])
  const [sections, setSections] = useState<any[]>([])
  const [assigns, setAssigns] = useState<any[]>([])
  const [students, setStudents] = useState<any[]>([])
  const [notice, setNotice] = useState<Notice>(null)
  const [u, setU] = useState({ email: '', full_name: '', role: 'faculty', password: '', student_id: '' })
  const [c, setC] = useState({ code: '', name: '', branch: '', semester: '' })
  const [s, setS] = useState({ branch: '', semester: '', name: '' })
  const [a, setA] = useState({ faculty_id: '', course_id: '', section_id: '' })
  const load = () => {
    UserAPI.list().then(r => setUsers(r.data)); CourseAPI.list().then(r => setCourses(r.data)); SectionAPI.list().then(r => setSections(r.data))
    AssignmentAPI.list().then(r => setAssigns(r.data)); StudentAPI.list({ limit: 1000 }).then(r => setStudents(r.data))
  }
  useEffect(load, [])
  const run = async (fn: () => Promise<any>, ok: string, after?: () => void) => { try { await fn(); setNotice({ kind: 'ok', text: ok }); after?.(); load() } catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) } }
  const faculty = users.filter(x => x.role === 'faculty' && x.is_active)
  return <>
    <PageTitle title="Administration" subtitle="Accounts, courses, sections and faculty assignments. Every change is audited." />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <div className="flex flex-wrap gap-2">{(['users', 'courses', 'assignments'] as const).map(t => <Button key={t} variant={tab === t ? 'primary' : 'secondary'} onClick={() => setTab(t)}>{t === 'courses' ? 'Courses & sections' : t[0].toUpperCase() + t.slice(1)}</Button>)}</div>
    {tab === 'users' && <>
      <Card><div className="mb-4 text-base font-semibold tracking-tight text-slate-900">Create account</div>
        <form className="grid md:grid-cols-6 gap-3 items-end" onSubmit={e => { e.preventDefault(); run(() => UserAPI.create({ ...u, student_id: u.role === 'student' ? Number(u.student_id) : undefined }), 'Account created.', () => setU({ email: '', full_name: '', role: 'faculty', password: '', student_id: '' })) }}>
          <Field label="Email"><Input type="email" required value={u.email} onChange={e => setU({ ...u, email: e.target.value })} /></Field>
          <Field label="Full name"><Input required value={u.full_name} onChange={e => setU({ ...u, full_name: e.target.value })} /></Field>
          <Field label="Role"><Select className="w-full" value={u.role} onChange={e => setU({ ...u, role: e.target.value })}><option value="faculty">Faculty</option><option value="admin">Administrator</option><option value="student">Student</option></Select></Field>
          {u.role === 'student' && <Field label="Student record"><Select className="w-full" required value={u.student_id} onChange={e => setU({ ...u, student_id: e.target.value })}><option value="">Choose…</option>{students.map(x => <option key={x.id} value={x.id}>{x.college_id} {x.full_name}</option>)}</Select></Field>}
          <Field label="Initial password"><Input type="password" autoComplete="new-password" required value={u.password} onChange={e => setU({ ...u, password: e.target.value })} /></Field>
          <Button type="submit">Create</Button></form></Card>
      <Card><SectionHeading eyebrow="Account management" title="User directory" description="Accounts and roles available to administrators." /><Table head={['Name', 'Email', 'Role', 'Status', 'Actions']}>
        {users.map(x => <tr key={x.id}><td>{x.full_name}</td><td>{x.email}</td><td>{x.role}</td><td><StatusBadge value={x.is_active ? 'active' : 'inactive'} /></td>
          <td className="flex flex-wrap gap-2">{x.id !== me?.id && (x.is_active ? <Button variant="secondary" onClick={() => window.confirm(`Deactivate ${x.email}? They are signed out immediately.`) && run(() => UserAPI.deactivate(x.id), 'Account deactivated.')}>Deactivate</Button>
            : <Button variant="secondary" onClick={() => run(() => UserAPI.activate(x.id), 'Account activated.')}>Activate</Button>)}
            <Button variant="ghost" onClick={() => { const p = window.prompt(`New password for ${x.email}:`); if (p) run(() => UserAPI.resetPassword(x.id, p), 'Password reset.') }}>Reset password</Button></td></tr>)}
      </Table></Card></>}
    {tab === 'courses' && <div className="grid lg:grid-cols-2 gap-6">
      <Card><div className="mb-4 text-base font-semibold tracking-tight text-slate-900">Courses</div>
        <form className="grid grid-cols-2 gap-2 mb-3" onSubmit={e => { e.preventDefault(); run(() => CourseAPI.create(c), 'Course created.', () => setC({ code: '', name: '', branch: '', semester: '' })) }}>
          <Input required placeholder="Code (CS301)" value={c.code} onChange={e => setC({ ...c, code: e.target.value })} /><Input required placeholder="Name" value={c.name} onChange={e => setC({ ...c, name: e.target.value })} />
          <Input placeholder="Branch" value={c.branch} onChange={e => setC({ ...c, branch: e.target.value })} /><Input placeholder="Semester" value={c.semester} onChange={e => setC({ ...c, semester: e.target.value })} />
          <Button type="submit" className="col-span-2">Add course</Button></form>
        <Table head={['Code', 'Name', '']}>{courses.map(x => <tr key={x.id}><td>{x.code}</td><td>{x.name}</td><td><Button variant="ghost" onClick={() => window.confirm(`Delete ${x.code}?`) && run(() => CourseAPI.remove(x.id), 'Course deleted.')}>Delete</Button></td></tr>)}
          {courses.length === 0 && <Empty cols={3}>No courses.</Empty>}</Table></Card>
      <Card><div className="mb-4 text-base font-semibold tracking-tight text-slate-900">Sections</div>
        <form className="grid grid-cols-3 gap-2 mb-3" onSubmit={e => { e.preventDefault(); run(() => SectionAPI.create(s), 'Section created.', () => setS({ branch: '', semester: '', name: '' })) }}>
          <Input required placeholder="Branch" value={s.branch} onChange={e => setS({ ...s, branch: e.target.value })} /><Input required placeholder="Semester" value={s.semester} onChange={e => setS({ ...s, semester: e.target.value })} />
          <Input required placeholder="Section" value={s.name} onChange={e => setS({ ...s, name: e.target.value })} /><Button type="submit" className="col-span-3">Add section</Button></form>
        <Table head={['Section']}>{sections.map(x => <tr key={x.id}><td>{x.label}</td></tr>)}{sections.length === 0 && <Empty cols={1}>No sections.</Empty>}</Table></Card></div>}
    {tab === 'assignments' && <Card><div className="mb-4 text-base font-semibold tracking-tight text-slate-900">Faculty assignments (faculty → course → section)</div>
      <form className="grid md:grid-cols-4 gap-2 mb-3" onSubmit={e => { e.preventDefault(); run(() => AssignmentAPI.create({ faculty_id: Number(a.faculty_id), course_id: Number(a.course_id), section_id: Number(a.section_id) }), 'Assignment created.') }}>
        <Select required value={a.faculty_id} onChange={e => setA({ ...a, faculty_id: e.target.value })}><option value="">Faculty…</option>{faculty.map(x => <option key={x.id} value={x.id}>{x.full_name}</option>)}</Select>
        <Select required value={a.course_id} onChange={e => setA({ ...a, course_id: e.target.value })}><option value="">Course…</option>{courses.map(x => <option key={x.id} value={x.id}>{x.code}</option>)}</Select>
        <Select required value={a.section_id} onChange={e => setA({ ...a, section_id: e.target.value })}><option value="">Section…</option>{sections.map(x => <option key={x.id} value={x.id}>{x.label}</option>)}</Select>
        <Button type="submit">Assign</Button></form>
      <Table head={['Faculty', 'Course', 'Section', '']}>{assigns.map(x => <tr key={x.id}><td>{x.faculty_name}</td><td>{x.course_code} — {x.course_name}</td><td>{x.section_label}</td>
        <td><Button variant="ghost" onClick={() => window.confirm('Remove this assignment?') && run(() => AssignmentAPI.remove(x.id), 'Assignment removed.')}>Remove</Button></td></tr>)}
        {assigns.length === 0 && <Empty cols={4}>No assignments. Faculty cannot create sessions until assigned.</Empty>}</Table></Card>}
  </>
}
