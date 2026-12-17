import { useEffect, useState } from 'react'
import { AuditAPI, errMsg } from '../services/api'
import { Card, Empty, Field, Input, NoticeBox, PageTitle, Table, dt, SectionHeading } from '../components/ui'

export default function Audit() {
  const [action, setAction] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [rows, setRows] = useState<any[]>([])
  const [error, setError] = useState('')
  useEffect(() => { const t = setTimeout(() => AuditAPI.list({ action: action || undefined, date_from: from || undefined, date_to: to || undefined }).then(r => { setRows(r.data); setError('') }).catch(e => setError(errMsg(e))), 250); return () => clearTimeout(t) }, [action, from, to])
  return <>
    <PageTitle title="Audit Log" subtitle="Administrators see all entries; faculty see their own actions." />
    <Card><SectionHeading eyebrow="Refine results" title="Filters" description="Narrow the activity log by action and date." /><div className="flex flex-wrap items-end gap-4"><Field label="Action starts with"><Input value={action} placeholder="e.g. attendance." onChange={e => setAction(e.target.value)} /></Field>
      <Field label="From"><Input type="date" value={from} onChange={e => setFrom(e.target.value)} /></Field><Field label="To"><Input type="date" value={to} onChange={e => setTo(e.target.value)} /></Field></div></Card>
    <NoticeBox notice={error ? { kind: 'error', text: error } : null} />
    <Card><SectionHeading eyebrow="Results" title="Audit entries" description="A record of actions available to your role." /><Table head={['Time', 'Actor', 'Action', 'Record', 'Reason', 'Details']}>
      {rows.map(r => <tr key={r.id}><td className="whitespace-nowrap">{dt(r.timestamp)}</td><td>{r.actor_email || '—'}</td><td className="font-mono text-xs">{r.action}</td><td>{r.record_type} {r.record_id}</td><td>{r.reason || '—'}</td><td className="text-xs text-slate-500 max-w-xs break-all">{r.details}</td></tr>)}
      {rows.length === 0 && <Empty cols={6}>No entries.</Empty>}</Table></Card>
  </>
}
