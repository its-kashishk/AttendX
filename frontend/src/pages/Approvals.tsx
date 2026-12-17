import { useEffect, useState } from 'react'
import { CCTVAPI, errMsg } from '../services/api'
import { Button, Card, Empty, Input, NoticeBox, Notice, PageTitle, Select, StatusBadge, Table, dt, SectionHeading } from '../components/ui'

function ReviewRow({ s, onDone }: { s: any, onDone: (n: Notice) => void }) {
  const [reason, setReason] = useState('')
  const [final, setFinal] = useState(s.suggested_outcome === 'PRESENT' ? 'present' : '')
  const send = async (action: string) => {
    try {
      await CCTVAPI.review(s.id, { action, reason: reason || undefined, final_status: action === 'approve' && final ? final : undefined })
      onDone({ kind: 'ok', text: `${s.student_name}: ${action.replace(/_/g, ' ')} recorded.` })
    } catch (e) { onDone({ kind: 'error', text: errMsg(e) }) }
  }
  return <tr>
    <td>#{s.session_id}</td><td><span className="font-mono">{s.college_id}</span> {s.student_name}</td>
    <td>{s.positive_checkpoints}/{s.required_checkpoints}<div className="text-xs text-slate-500">{s.inconclusive_checkpoints} inconclusive · {s.camera_unavailable_checkpoints} camera unavailable</div></td>
    <td><StatusBadge value={s.suggested_outcome} /><div className="text-xs text-slate-500 max-w-xs">{s.explanation}</div>{s.review_status === 'NEEDS_MANUAL_CHECK' && <div className="text-xs text-orange-700">Manual check: {s.review_reason}</div>}</td>
    <td className="space-y-2 min-w-64">
      <div className="flex flex-wrap gap-2"><Select value={final} onChange={e => setFinal(e.target.value)}><option value="">Final status…</option><option value="present">present</option><option value="absent">absent</option></Select>
        <Input placeholder="Reason (required unless approving as suggested)" value={reason} onChange={e => setReason(e.target.value)} /></div>
      <div className="flex flex-wrap gap-2"><Button onClick={() => send('approve')} disabled={!final}>Approve</Button><Button variant="secondary" onClick={() => send('reject')}>Reject</Button>
        {s.review_status !== 'NEEDS_MANUAL_CHECK' && <Button variant="ghost" onClick={() => send('needs_manual_check')}>Needs manual check</Button>}</div></td></tr>
}

export default function Approvals() {
  const [pending, setPending] = useState<any[]>([])
  const [history, setHistory] = useState<any[]>([])
  const [notice, setNotice] = useState<Notice>(null)
  const [tab, setTab] = useState<'pending' | 'history'>('pending')
  const load = () => { CCTVAPI.pending().then(r => setPending(r.data)).catch(e => setNotice({ kind: 'error', text: errMsg(e) })); CCTVAPI.history().then(r => setHistory(r.data)).catch(() => { }) }
  useEffect(load, [])
  return <>
    <PageTitle title="CCTV Approval Queue" subtitle="Only the session's faculty owner or an administrator can decide. Approval is the only way a CCTV suggestion becomes attendance." />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <div className="flex flex-wrap gap-2"><Button variant={tab === 'pending' ? 'primary' : 'secondary'} onClick={() => setTab('pending')}>Pending ({pending.length})</Button><Button variant={tab === 'history' ? 'primary' : 'secondary'} onClick={() => setTab('history')}>History</Button></div>
    {tab === 'pending' ? <Card><SectionHeading eyebrow="Review queue" title="Pending decisions" description="Review the evidence and choose a decision." /><Table head={['Session', 'Student', 'Evidence', 'Suggestion', 'Decision']}>
      {pending.map(s => <ReviewRow key={s.id} s={s} onDone={n => { setNotice(n); load() }} />)}
      {pending.length === 0 && <Empty cols={5}>Nothing to review.</Empty>}</Table></Card>
      : <Card><SectionHeading eyebrow="Review history" title="Decisions" description="Previously reviewed CCTV suggestions." /><Table head={['Session', 'Student', 'Suggestion', 'Decision', 'Final', 'Reviewer', 'When', 'Reason']}>
        {history.map(s => <tr key={s.id}><td>#{s.session_id}</td><td>{s.college_id} {s.student_name}</td><td><StatusBadge value={s.suggested_outcome} /></td><td><StatusBadge value={s.review_status} /></td><td>{s.final_status || '—'}</td><td>{s.reviewer_name}</td><td>{dt(s.reviewed_at)}</td><td>{s.review_reason || '—'}</td></tr>)}
        {history.length === 0 && <Empty cols={8}>No decisions yet.</Empty>}</Table></Card>}
  </>
}
