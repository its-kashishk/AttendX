import { useEffect, useState } from 'react'
import { CourseAPI, SectionAPI, SessionAPI } from '../services/api'
import { Field, Input, Select } from './ui'

export type FilterValue = { course_id?: number, section_id?: number, session_id?: number, date_from?: string, date_to?: string }
type Props = { value: FilterValue, onChange: (v: FilterValue) => void, show?: ('course' | 'section' | 'session' | 'dates')[] }

/** Course / section / session / date filters loaded from the API (already scoped to the user). */
export default function Filters({ value, onChange, show = ['course', 'section', 'dates'] }: Props) {
  const [courses, setCourses] = useState<any[]>([])
  const [sections, setSections] = useState<any[]>([])
  const [sessions, setSessions] = useState<any[]>([])
  useEffect(() => {
    CourseAPI.list().then(r => setCourses(r.data)).catch(() => { })
    SectionAPI.list().then(r => setSections(r.data)).catch(() => { })
    if (show.includes('session')) SessionAPI.list().then(r => setSessions(r.data)).catch(() => { })
  }, [])
  const num = (v: string) => v ? Number(v) : undefined
  const set = (k: keyof FilterValue, v: any) => onChange({ ...value, [k]: v || undefined })
  return (
    <div className="flex flex-wrap gap-3 items-end">
      {show.includes('course') && <Field label="Course"><Select value={value.course_id ?? ''} onChange={e => set('course_id', num(e.target.value))}>
        <option value="">All courses</option>{courses.map(c => <option key={c.id} value={c.id}>{c.code} — {c.name}</option>)}</Select></Field>}
      {show.includes('section') && <Field label="Section"><Select value={value.section_id ?? ''} onChange={e => set('section_id', num(e.target.value))}>
        <option value="">All sections</option>{sections.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</Select></Field>}
      {show.includes('session') && <Field label="Session"><Select value={value.session_id ?? ''} onChange={e => set('session_id', num(e.target.value))}>
        <option value="">All sessions</option>{sessions.map(s => <option key={s.id} value={s.id}>#{s.id} {s.course_code} {s.section_label} ({s.status})</option>)}</Select></Field>}
      {show.includes('dates') && <>
        <Field label="From"><Input type="date" value={value.date_from ?? ''} onChange={e => set('date_from', e.target.value)} /></Field>
        <Field label="To"><Input type="date" value={value.date_to ?? ''} onChange={e => set('date_to', e.target.value)} /></Field></>}
    </div>)
}
