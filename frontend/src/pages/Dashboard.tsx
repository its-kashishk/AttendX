import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AnalyticsAPI, errMsg } from '../services/api'
import { Card, NoticeBox, PageTitle, dt } from '../components/ui'
import Filters, { FilterValue } from '../components/Filters'

const Stat = ({ label, value, hint }: { label: string, value: any, hint?: string }) => (
  <Card><div className="text-xs text-slate-500">{label}</div><div className="text-2xl font-bold mt-1">{value ?? '—'}</div>{hint && <div className="text-xs text-slate-400 mt-1">{hint}</div>}</Card>)

export default function Dashboard() {
  const [f, setF] = useState<FilterValue>({})
  const [o, setO] = useState<any>(null)
  const [trend, setTrend] = useState<any[]>([])
  const [sec, setSec] = useState<any[]>([])
  const [recent, setRecent] = useState<any[]>([])
  const [error, setError] = useState('')
  useEffect(() => {
    const p = { course_id: f.course_id, section_id: f.section_id }
    Promise.all([AnalyticsAPI.overview(p), AnalyticsAPI.trends({ ...p, days: 14 }), AnalyticsAPI.sectionWise({ course_id: f.course_id }), AnalyticsAPI.recent()])
      .then(([a, b, c, d]) => { setO(a.data); setTrend(b.data); setSec(c.data); setRecent(d.data); setError('') })
      .catch(e => setError(errMsg(e)))
  }, [f.course_id, f.section_id])
  return <>
    <PageTitle title="Dashboard" subtitle="All figures are live database queries limited to the classes you can access." />
    <Card><Filters value={f} onChange={setF} show={['course', 'section']} /></Card>
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    {!o && !error && <div className="grid grid-cols-2 md:grid-cols-4 gap-4">{[...Array(8)].map((_, i) => <div key={i} className="h-24 bg-slate-200 rounded-xl animate-pulse" />)}</div>}
    {o && <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      <Stat label="Total students" value={o.total_students} hint={`${o.active_students} active`} />
      <Stat label="Present today" value={o.present_today} hint={`${o.sessions_today} session(s) today`} />
      <Stat label="Not present today" value={o.absent_today} hint="Completed sessions today only" />
      <Stat label="Active sessions" value={o.active_sessions} />
      <Stat label="Pending CCTV reviews" value={o.pending_approvals} />
      <Stat label="Average attendance" value={o.attendance_percentage_avg === null ? '—' : `${o.attendance_percentage_avg}%`} hint={`${o.students_with_eligible_sessions} students with completed sessions`} />
      <Stat label={`Below ${o.low_attendance_threshold}%`} value={o.low_attendance_count} />
      <Stat label="Sessions (all time)" value={o.total_sessions} />
    </div>}
    <div className="grid lg:grid-cols-2 gap-6">
      <Card><div className="font-semibold mb-3">Last 14 days</div>
        <ResponsiveContainer width="100%" height={260}><BarChart data={trend}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" tick={{ fontSize: 10 }} /><YAxis allowDecimals={false} /><Tooltip /><Legend />
          <Bar dataKey="present" name="Present" fill="#10b981" /><Bar dataKey="absent" name="Not present" fill="#f87171" /></BarChart></ResponsiveContainer></Card>
      <Card><div className="font-semibold mb-3">Average attendance by section</div>
        {sec.length === 0 ? <div className="py-16 text-center text-slate-400 text-sm">No sections in scope</div> :
          <ResponsiveContainer width="100%" height={260}><BarChart data={sec}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="section" tick={{ fontSize: 10 }} /><YAxis domain={[0, 100]} /><Tooltip /><Bar dataKey="avg_percentage" name="Avg %" fill="#6366f1" /></BarChart></ResponsiveContainer>}</Card>
    </div>
    <Card><div className="font-semibold mb-3">Recent activity</div>
      {recent.length === 0 ? <div className="text-sm text-slate-400">No activity yet.</div> :
        <ul className="text-sm divide-y">{recent.map((r, i) => <li key={i} className="py-2 flex justify-between"><span>{r.action} <span className="text-slate-400">{r.record_type} {r.record_id}</span></span><span className="text-slate-500">{r.actor} · {dt(r.timestamp)}</span></li>)}</ul>}</Card>
  </>
}
