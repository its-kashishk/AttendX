import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AnalyticsAPI, errMsg } from '../services/api'
import { Card, Field, NoticeBox, PageTitle, Select, SectionHeading } from '../components/ui'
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
    <PageTitle title="Analytics" subtitle="Explore attendance trends and section-level results." />
    <Card><SectionHeading eyebrow="Explore data" title="Analytics scope" description="Filter results by course, section and reporting period." /><div className="flex flex-wrap gap-3 items-end"><Filters value={f} onChange={setF} show={['course', 'section']} />
      <Field label="Period"><Select value={days} onChange={e => setDays(Number(e.target.value))}>{[7, 14, 30, 60, 90].map(d => <option key={d} value={d}>Last {d} days</option>)}</Select></Field></div></Card>
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    <Card><SectionHeading eyebrow="Trends" title="Daily attendance" description="Present and not-present counts over the selected period." /><ResponsiveContainer width="100%" height={280}><LineChart data={trend}><CartesianGrid stroke="#e8ecf2" vertical={false} /><XAxis dataKey="date" tick={{ fontSize: 10 }} /><YAxis allowDecimals={false} /><Tooltip /><Legend />
      <Line dataKey="present" name="Present" stroke="#6530d8" /><Line dataKey="absent" name="Not present" stroke="#b8a2e7" /></LineChart></ResponsiveContainer></Card>
    <div className="grid lg:grid-cols-2 gap-6">
      <Card><div className="font-semibold mb-2">Attendance distribution (students)</div><ResponsiveContainer width="100%" height={260}><BarChart data={dist}><CartesianGrid stroke="#e8ecf2" vertical={false} /><XAxis dataKey="range" tick={{ fontSize: 10 }} /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="count" fill="#6530d8" radius={[4,4,0,0]} /></BarChart></ResponsiveContainer></Card>
      <Card><div className="font-semibold mb-2">Section averages</div><ResponsiveContainer width="100%" height={260}><BarChart data={sec}><CartesianGrid stroke="#e8ecf2" vertical={false} /><XAxis dataKey="section" tick={{ fontSize: 10 }} /><YAxis domain={[0, 100]} /><Tooltip /><Bar dataKey="avg_percentage" name="Avg %" fill="#9472dd" radius={[4,4,0,0]} /></BarChart></ResponsiveContainer></Card>
    </div>
  </>
}
