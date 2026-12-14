import { useEffect, useState } from 'react'
import { StudentAPI, errMsg } from '../services/api'
import { Badge, Button, Card, Field, NoticeBox, Notice, PageTitle, Select } from '../components/ui'
import { useCamera } from '../components/useCamera'
import ModelBanner from '../components/ModelBanner'

const MIN = 3, MAX = 10

type ImageResult = {
  image: number
  status: 'accepted' | 'rejected'
  reason?: string | null
  detector_confidence?: number | null
  quality?: any
}

/** Multi-image enrollment with per-image accept/reject feedback from the genuine pipeline. */
export default function Enrollment() {
  const cam = useCamera()
  const [students, setStudents] = useState<any[]>([])
  const [selected, setSelected] = useState<number | ''>('')
  const [images, setImages] = useState<string[]>([])
  const [results, setResults] = useState<ImageResult[]>([])
  const [notice, setNotice] = useState<Notice>(null)
  const [ready, setReady] = useState(false)
  const [busy, setBusy] = useState(false)
  useEffect(() => { StudentAPI.list({ status: 'active' }).then(r => setStudents(r.data)) }, [])
  const capture = () => {
    const b = cam.capture()
    if (b && images.length < MAX) {
      setImages([...images, b])
      setResults([])
    }
  }
  const remove = (index: number) => {
    setImages(images.filter((_, j) => j !== index))
    setResults([])
  }
  const enroll = async () => {
    if (!selected) return setNotice({ kind: 'error', text: 'Select a student.' })
    setBusy(true)
    setResults([])
    try {
      const r = await StudentAPI.enroll(Number(selected), images)
      setResults(r.data.results || [])
      const rejected = (r.data.results || []).filter((x: ImageResult) => x.status === 'rejected').length
      setNotice({
        kind: 'ok',
        text: `${r.data.templates} template(s) stored for this student` +
          (rejected ? `; ${rejected} image(s) rejected (see below)` : '.'),
      })
      if (!rejected) setImages([])
    } catch (e: any) {
      const detail = e?.response?.data?.detail
      if (detail && Array.isArray(detail.results)) setResults(detail.results)
      setNotice({ kind: 'error', text: errMsg(e) })
    } finally {
      setBusy(false)
    }
  }
  return <>
    <PageTitle title="Face Enrollment" subtitle={`Capture ${MIN}–${MAX} varied, well-lit, frontal images. Each capture is validated separately; at least ${MIN} must pass. Only consented students should be enrolled.`} />
    <ModelBanner onStatus={setReady} />
    <NoticeBox notice={notice || (cam.error ? { kind: 'error', text: cam.error } : null)} onClose={() => setNotice(null)} />
    <Card><div className="flex flex-wrap gap-3 items-end">
      <Field label="Student"><Select value={selected} onChange={e => setSelected(e.target.value ? Number(e.target.value) : '')}><option value="">Choose…</option>
        {students.map(s => <option key={s.id} value={s.id}>{s.college_id} — {s.full_name}{s.face_enrolled ? ' (enrolled)' : ''}</option>)}</Select></Field>
      <Field label="Camera"><Select value={cam.deviceId} onChange={e => cam.setDeviceId(e.target.value)}><option value="">Default camera</option>
        {cam.devices.map(d => <option key={d.deviceId} value={d.deviceId}>{d.label || 'Camera'}</option>)}</Select></Field>
      {!cam.on ? <Button onClick={cam.start}>Start camera</Button> : <Button variant="secondary" onClick={cam.stop}>Stop camera</Button>}
      <Button variant="secondary" onClick={capture} disabled={!cam.on || images.length >= MAX}>Capture</Button>
    </div></Card>
    <div className="grid lg:grid-cols-2 gap-6">
      <Card><video ref={cam.videoRef} className="w-full bg-black rounded-lg aspect-video" muted playsInline /><canvas ref={cam.canvasRef} className="hidden" /></Card>
      <Card>
        <div className="font-semibold mb-2">Captured ({images.length}/{MAX})</div>
        {images.length === 0 ? <div className="py-10 text-center text-slate-400 text-sm">No captures yet.</div> :
          <div className="grid grid-cols-3 gap-2">{images.map((b, i) => {
            const res = results.find(r => r.image === i + 1)
            return <div key={i} className="relative">
              <img src={b} alt={`Capture ${i + 1}`} className={`w-full h-24 object-cover rounded border ${res?.status === 'rejected' ? 'ring-2 ring-red-400' : res?.status === 'accepted' ? 'ring-2 ring-emerald-400' : ''}`} />
              <span className="absolute bottom-1 left-1"><Badge color={res?.status === 'rejected' ? 'bg-red-50 text-red-700' : res?.status === 'accepted' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}>{i + 1}{res ? ` · ${res.status}` : ''}</Badge></span>
              <button onClick={() => remove(i)} className="absolute top-1 right-1 bg-red-600 text-white text-xs px-1.5 rounded" aria-label={`Remove capture ${i + 1}`}>✕</button>
            </div>
          })}</div>}
        <Button onClick={enroll} className="w-full mt-4" disabled={!ready || busy || images.length < MIN || !selected}>{busy ? 'Enrolling…' : 'Enroll / replace templates'}</Button>
        <p className="text-xs text-slate-500 mt-2">Images are processed into face templates; templates are never returned by the API.</p>
      </Card>
    </div>
    {results.length > 0 && <Card>
      <div className="font-semibold mb-2">Per-image result</div>
      <ul className="divide-y text-sm">
        {results.map(r => <li key={r.image} className="py-2 flex flex-wrap items-start gap-2">
          <Badge color={r.status === 'accepted' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}>Image {r.image}: {r.status}</Badge>
          {r.status === 'rejected' ? <span className="text-red-700">{r.reason}</span> :
            <span className="text-slate-600">detector confidence {Number(r.detector_confidence ?? 0).toFixed(2)}
              {r.quality?.scores?.blur_laplacian !== undefined ? ` · sharpness ${r.quality.scores.blur_laplacian}` : ''}</span>}
        </li>)}
      </ul>
    </Card>}
  </>
}
