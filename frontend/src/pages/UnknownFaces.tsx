import { useEffect, useState } from 'react'
import { UnknownFaceAPI, errMsg } from '../services/api'
import { Badge, Button, Card, Empty, Field, NoticeBox, Notice, PageTitle, Select, Table, dt, SectionHeading } from '../components/ui'
import { useAuth } from '../contexts/AuthContext'

/**
 * Review queue for faces that did not match an enrolled student.
 * Records contain metadata only: no image, crop, embedding or candidate identity.
 */
export default function UnknownFaces() {
  const { user } = useAuth()
  const [rows, setRows] = useState<any[]>([])
  const [stats, setStats] = useState<any>(null)
  const [status, setStatus] = useState('')
  const [notice, setNotice] = useState<Notice>(null)
  const [busy, setBusy] = useState(false)
  const load = () => {
    UnknownFaceAPI.list(status ? { status } : {}).then(r => setRows(r.data)).catch(e => setNotice({ kind: 'error', text: errMsg(e) }))
    UnknownFaceAPI.stats().then(r => setStats(r.data)).catch(() => { })
  }
  useEffect(load, [status])
  const acknowledge = async (id: number) => {
    try { await UnknownFaceAPI.acknowledge(id); load() }
    catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) }
  }
  const purge = async () => {
    if (!confirm('Delete expired unknown-face records? This cannot be undone.')) return
    setBusy(true)
    try {
      const r = await UnknownFaceAPI.purge()
      setNotice({ kind: 'ok', text: `Deleted ${r.data.deleted} expired record(s).` })
      load()
    } catch (e) { setNotice({ kind: 'error', text: errMsg(e) }) } finally { setBusy(false) }
  }
  return <>
    <PageTitle title="Unknown Faces" subtitle="Faces that did not match an enrolled student during a class session. Metadata only: no images or biometric templates are stored." />
    <NoticeBox notice={notice} onClose={() => setNotice(null)} />
    <div className="grid sm:grid-cols-3 gap-4">
      <Card><div className="text-xs text-slate-500">Total events</div><div className="text-2xl font-semibold tracking-tight mt-1">{stats?.total ?? '—'}</div></Card>
      <Card><div className="text-xs text-slate-500">Last 24 hours</div><div className="text-2xl font-semibold tracking-tight mt-1">{stats?.last_24h ?? '—'}</div></Card>
      <Card><div className="text-xs text-slate-500">Retention</div><div className="text-2xl font-semibold tracking-tight mt-1">{stats?.retention_days ?? '—'} days</div><div className="text-xs text-slate-400 mt-1">Images stored: no</div></Card>
    </div>
    <Card>
      <SectionHeading eyebrow="Event review" title="Unknown-face events" description="Review metadata; images and templates are not stored." />
      <div className="flex flex-wrap gap-3 items-end mb-4">
        <Field label="Status"><Select value={status} onChange={e => setStatus(e.target.value)}>
          <option value="">All</option><option value="unknown">Unknown</option><option value="ambiguous">Ambiguous</option>
        </Select></Field>
        <Button variant="secondary" onClick={load}>Refresh</Button>
        {user?.role === 'admin' && <Button variant="danger" onClick={purge} disabled={busy}>Purge expired</Button>}
      </div>
      <Table head={['Detected', 'Session', 'Source', 'Status', 'Best score', 'Quality', 'Liveness', 'Acknowledged', '']}>
        {rows.length === 0 ? <Empty cols={9}>No unknown-face events recorded.</Empty> : rows.map(r => <tr key={r.id}>
          <td>{dt(r.detected_at)}</td>
          <td>{r.session_id ?? '—'}</td>
          <td>{r.camera_source || '—'}</td>
          <td><Badge color={r.status === 'ambiguous' ? 'bg-amber-50 text-amber-800' : 'bg-red-50 text-red-700'}>{r.status}</Badge></td>
          <td>{r.best_score == null ? '—' : Number(r.best_score).toFixed(3)}{r.threshold != null ? ` / ${Number(r.threshold).toFixed(3)}` : ''}</td>
          <td>{r.quality_status || '—'}</td>
          <td>{r.liveness_status || '—'}</td>
          <td>{r.acknowledged_at ? `${r.acknowledged_by_name || r.acknowledged_by || ''} · ${dt(r.acknowledged_at)}` : '—'}</td>
          <td>{!r.acknowledged_at && <Button variant="ghost" onClick={() => acknowledge(r.id)}>Acknowledge</Button>}</td>
        </tr>)}
      </Table>
      <p className="text-xs text-slate-500 mt-3">For privacy, events never contain a snapshot, embedding or candidate student identity. Use them as a prompt for human review only.</p>
    </Card>
  </>
}
