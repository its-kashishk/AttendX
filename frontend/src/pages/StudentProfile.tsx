import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { StudentAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Field, Input, NoticeBox, Notice, PageTitle, StatusBadge, Table, dt, pct, SectionHeading } from '../components/ui'

export default function StudentProfile() {
  const { id } = useParams()
  const sid = Number(id)
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const [s, setS] = useState<any>(null)
  const [enr, setEnr] = useState<any>(null)
  const [att, setAtt] = useState<any>(null)
  const [edit, setEdit] = useState<any>(null)
  const [notice, setNotice] = useState<Notice>(null)
  const load = () => {
    StudentAPI.get(sid).then(r => setS(r.data)).catch(e => setNotice({ kind: 'error', text: errMsg(e) }))
    StudentAPI.status(sid).then(r => setEnr(r.data)).catch(() => { })
    StudentAPI.attendance(sid).then(r => setAtt(r.data)).catch(() => { })
  }
  useEffect(load, [sid])
  const save = async () => {
    try { await StudentAPI.update(sid, edit); setEdit(null); setNotice({ kind: 'ok', text: 'Saved.' }); load() } catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) }
  }
  const deleteBio = async () => {
    const reason = window.prompt('Reason for deleting this student\'s face templates (e.g. consent withdrawn):')
    if (!reason) return
    try { const r = await StudentAPI.deleteBiometrics(sid, reason); setNotice({ kind: 'ok', text: `${r.data.templates_deleted} template(s) deleted.` }); load() } catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) }
  }
  if (!s) return <NoticeBox notice={notice || { kind: 'info', text: 'Loading…' }} />
  return <>
    <PageTitle title={s.full_name} subtitle={`${s.college_id} · ${s.branch} / Sem ${s.semester} / Section ${s.section}`}
      actions={isAdmin && !edit ? <Button variant="secondary" onClick={() => setEdit({ full_name: s.full_name, branch: s.branch, semester: s.semester, section: s.section, email: s.email || '' })}>Edit</Button> : undefined} />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    {edit && <Card><div className="grid md:grid-cols-5 gap-3 items-end">
      {['full_name', 'branch', 'semester', 'section', 'email'].map(k => <Field key={k} label={k.replace('_', ' ')}><Input value={edit[k]} onChange={e => setEdit({ ...edit, [k]: e.target.value })} /></Field>)}
      <div className="flex flex-wrap gap-2"><Button onClick={save}>Save</Button><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button></div></div></Card>}
    <div className="grid md:grid-cols-3 gap-4">
      <Card><div className="text-xs text-slate-500">Status</div><StatusBadge value={s.enrollment_status} /></Card>
      <Card><div className="text-xs text-slate-500">Attendance</div><div className="text-2xl font-semibold tracking-tight">{att ? pct(att.summary.percentage) : '…'}</div>
        {att && <div className="text-xs text-slate-500">{att.summary.attended_sessions}/{att.summary.eligible_sessions} completed sessions</div>}</Card>
      <Card><div className="text-xs text-slate-500">Face enrollment</div><div className="font-semibold">{enr?.face_enrolled ? `${enr.templates} template(s)` : 'Not enrolled'}</div>
        {enr?.model_versions?.length > 0 && <div className="text-xs text-slate-500">Model: {enr.model_versions.join(', ')}</div>}
        {isAdmin && enr?.templates > 0 && <Button variant="danger" className="mt-2" onClick={deleteBio}>Delete face data</Button>}</Card>
    </div>
    <Card><SectionHeading eyebrow="Student record" title="Attendance history" description="Session records available for this student." />
      <Table head={['Session', 'Course', 'Status', 'Source', 'Recorded']}>
        {att?.records.map((r: any) => <tr key={r.id}><td>{dt(r.session_start)}</td><td>{r.course_code}</td><td><StatusBadge value={r.status} /></td><td>{r.source}</td><td>{dt(r.timestamp)}</td></tr>)}
        {att && att.records.length === 0 && <Empty cols={5}>No attendance records.</Empty>}
      </Table></Card>
  </>
}
