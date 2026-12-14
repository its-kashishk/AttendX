import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AnalyticsAPI, errMsg } from '../services/api'
import { Card, Field, NoticeBox, PageTitle, Select } from '../components/ui'
import Filters, { FilterValue } from '../components/Filters'

export default function Analytics() {
  const [f, setF] = useState<FilterValue>({})
  const [days, setDays] = useState(30)
  const [trend, setTrend] = useState<any[]>([])
  const [dist, setDist] = useState<any[]>([])
  const [sec, setSec] = useState<any[]>([])
  const [error, setError] = useState('')
  useEffect(() => {
    const p = { course_id: f.course_id, section_id: f.section_id }
    Promise.all([AnalyticsAPI.trends({ ...p, days }), AnalyticsAPI.distribution(p), AnalyticsAPI.sectionWise({ course_id: f.course_id })])
      .then(([a, b, c]) => { setTrend(a.data); setDist(b.data); setSec(c.data); setError('') }).catch(e => setError(errMsg(e)))
  }, [f, days])
  return <>
    <PageTitle title="Analytics" />
    <Card><div className="flex flex-wrap gap-3 items-end"><Filters value={f} onChange={setF} show={['course', 'section']} />
      <Field label="Period"><Select value={days} onChange={e => setDays(Number(e.target.value))}>{[7, 14, 30, 60, 90].map(d => <option key={d} value={d}>Last {d} days</option>)}</Select></Field></div></Card>
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    <Card><div className="font-semibold mb-2">Daily trend</div><ResponsiveContainer width="100%" height={280}><LineChart data={trend}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" tick={{ fontSize: 10 }} /><YAxis allowDecimals={false} /><Tooltip /><Legend />
      <Line dataKey="present" name="Present" stroke="#10b981" /><Line dataKey="absent" name="Not present" stroke="#ef4444" /></LineChart></ResponsiveContainer></Card>
    <div className="grid lg:grid-cols-2 gap-6">
      <Card><div className="font-semibold mb-2">Attendance distribution (students)</div><ResponsiveContainer width="100%" height={260}><BarChart data={dist}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="range" tick={{ fontSize: 10 }} /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="count" fill="#6366f1" /></BarChart></ResponsiveContainer></Card>
      <Card><div className="font-semibold mb-2">Section averages</div><ResponsiveContainer width="100%" height={260}><BarChart data={sec}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="section" tick={{ fontSize: 10 }} /><YAxis domain={[0, 100]} /><Tooltip /><Bar dataKey="avg_percentage" name="Avg %" fill="#0ea5e9" /></BarChart></ResponsiveContainer></Card>
    </div>
  </>
}
