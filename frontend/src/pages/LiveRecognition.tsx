import { useEffect, useMemo, useRef, useState } from 'react'
import { RecognitionAPI, errMsg } from '../services/api'
import { useCamera } from '../components/useCamera'
import ModelBanner from '../components/ModelBanner'

type DecisionState =
  | 'no_face' | 'low_quality' | 'pad_unavailable' | 'spoof_suspected' | 'pad_uncertain'
  | 'identity_unknown' | 'identity_ambiguous' | 'recognized_preview_blocked' | 'model_error' | 'ready'

function deriveDecision(result: any): { state: DecisionState; title: string; tone: string; detail: string } {
  if (!result) return { state: 'ready', title: 'Waiting for frame', tone: 'slate', detail: 'Start camera and run a scan.' }
  const status = result.status
  const pad = result.pad_advisory || {}
  if (status === 'invalid_image' || status === 'model_error') return { state: 'model_error', title: 'Model / frame error', tone: 'red', detail: result.quality_reason || result.liveness_reason || 'The frame could not be processed.' }
  if (status === 'no_face' || (result.face_count ?? 0) === 0) return { state: 'no_face', title: 'No face detected', tone: 'slate', detail: 'Position one face in frame with even lighting.' }
  if ((result.face_count ?? 0) > 1) return { state: 'low_quality', title: 'Multiple faces detected', tone: 'amber', detail: 'Only one face is allowed for this demo flow.' }
  if (status === 'quality_rejected') return { state: 'low_quality', title: 'Low face quality', tone: 'amber', detail: result.quality_reason || 'Face quality did not pass the gate.' }
  if (pad.advisory_label === 'PAD_UNAVAILABLE') return { state: 'pad_unavailable', title: 'PAD unavailable', tone: 'red', detail: pad.message || 'PAD score is unavailable.' }
  if (pad.advisory_label === 'LIKELY_SPOOF_ADVISORY') return { state: 'spoof_suspected', title: 'Spoof suspected (advisory)', tone: 'red', detail: 'Model-derived PAD score suggests presentation attack. Attendance preview is blocked.' }
  if (pad.advisory_label === 'UNCERTAIN_ADVISORY') return { state: 'pad_uncertain', title: 'PAD uncertain (advisory)', tone: 'amber', detail: 'PAD score is between advisory thresholds. Attendance preview is blocked.' }
  if (status === 'ambiguous') return { state: 'identity_ambiguous', title: 'Identity ambiguous', tone: 'amber', detail: 'Top enrolled identities are too close. Do not mark attendance.' }
  if (status === 'unknown') return { state: 'identity_unknown', title: 'Identity unknown', tone: 'amber', detail: 'No enrolled identity matched above threshold.' }
  if (status === 'recognized') return { state: 'recognized_preview_blocked', title: 'Recognized, but attendance blocked', tone: 'emerald', detail: 'Identity matched and PAD advisory passed, but PAD is UNVALIDATED so attendance eligibility is blocked.' }
  return { state: 'ready', title: status || 'Ready', tone: 'slate', detail: result.liveness_reason || 'No decision.' }
}

const toneClasses: Record<string, string> = {
  slate: 'border-slate-500/30 bg-slate-800/40 text-slate-100',
  amber: 'border-amber-400/30 bg-amber-500/10 text-amber-100',
  red: 'border-red-400/30 bg-red-500/10 text-red-100',
  emerald: 'border-emerald-400/30 bg-emerald-500/10 text-emerald-100',
}
const pct = (v: any) => (v === null || v === undefined || Number.isNaN(Number(v)) ? '—' : `${(Number(v) * 100).toFixed(2)}%`)
const num = (v: any, d = 3) => (v === null || v === undefined || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d))

function Stat({ label, value, sub, tone = 'slate' }: { label: string; value: string; sub?: string; tone?: string }) {
  const ring = tone === 'red' ? 'text-red-300' : tone === 'emerald' ? 'text-emerald-300' : tone === 'amber' ? 'text-amber-300' : 'text-violet-200'
  return <div className="rounded-lg border border-white/10 bg-white/[0.035] p-3.5">
    <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400">{label}</div>
    <div className={`mt-2 break-words text-lg font-semibold tracking-tight ${ring}`}>{value}</div>
    {sub && <div className="mt-1 text-xs text-slate-400">{sub}</div>}
  </div>
}

export default function LiveRecognition() {
  const cam = useCamera()
  const overlayRef = useRef<HTMLCanvasElement>(null)
  const [result, setResult] = useState<any>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [auto, setAuto] = useState(false)
  const [ready, setReady] = useState(false)
  const [previewRows, setPreviewRows] = useState<any[]>([])
  const [summary, setSummary] = useState<any>(null)

  const loadPreview = async () => {
    try { const r = await RecognitionAPI.demoPreviewList(); setPreviewRows(r.data.items || []); setSummary(r.data.summary) } catch { /* ignore */ }
  }
  useEffect(() => { loadPreview() }, [])

  const scan = async () => {
    const b = cam.capture(); if (!b) return
    setBusy(true)
    try {
      const r = await RecognitionAPI.demoPreview(b, 'mentor-demo')
      setResult(r.data); setError(''); setSummary(r.data.demo_preview?.summary)
      if (r.data.demo_preview?.row) setPreviewRows(rows => [r.data.demo_preview.row, ...rows].slice(0, 50))
    } catch (e) { setError(errMsg(e)); setAuto(false) }
    finally { setBusy(false) }
  }

  useEffect(() => { if (!auto || !cam.on) return; const id = setInterval(scan, 1800); return () => clearInterval(id) }, [auto, cam.on])
  useEffect(() => { if (!cam.on) setAuto(false) }, [cam.on])

  // draw bbox/landmarks overlay
  useEffect(() => {
    const video = cam.videoRef.current; const canvas = overlayRef.current
    if (!video || !canvas) return
    const w = video.clientWidth; const h = video.clientHeight
    canvas.width = w; canvas.height = h
    const ctx = canvas.getContext('2d'); if (!ctx) return
    ctx.clearRect(0, 0, w, h)
    const face = result?.primary_face
    const bbox = face?.bbox
    if (!bbox || !video.videoWidth || !video.videoHeight) return
    const sx = w / video.videoWidth; const sy = h / video.videoHeight
    const [x, y, bw, bh] = bbox
    ctx.strokeStyle = '#67e8f9'; ctx.lineWidth = 2; ctx.strokeRect(x * sx, y * sy, bw * sx, bh * sy)
    ctx.fillStyle = 'rgba(103,232,249,0.12)'; ctx.fillRect(x * sx, y * sy, bw * sx, bh * sy)
    const lm = face?.landmarks || []
    ctx.fillStyle = '#fbbf24'
    lm.forEach((p: number[]) => { ctx.beginPath(); ctx.arc(p[0] * sx, p[1] * sy, 3, 0, Math.PI * 2); ctx.fill() })
  }, [result, cam.on])

  const decision = useMemo(() => deriveDecision(result), [result])
  const pad = result?.pad_advisory || {}
  const match = result?.match || {}
  const face = result?.primary_face
  const padTone = pad.advisory_label === 'LIKELY_REAL_ADVISORY' ? 'emerald' : pad.advisory_label === 'LIKELY_SPOOF_ADVISORY' ? 'red' : 'amber'

  return <div className="min-w-0 rounded-2xl bg-[#1c172a] text-slate-100 p-4 sm:p-6 lg:p-7">
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-xs uppercase tracking-[0.28em] text-violet-300/90">AttendX / Live PAD Demo</div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">PAD + Face Recognition Attendance Preview</h1>
          <p className="mt-2 max-w-3xl text-sm text-slate-300">Live camera → YuNet detection → 5-landmark alignment → real FaceNox PAD ONNX inference → SFace embedding → cosine matching. <span className="text-amber-300">PAD is UNVALIDATED; no real attendance is written.</span></p>
        </div>
        <div className="rounded-2xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
          <div className="font-medium">Safety state</div>
          <div className="text-amber-200/90">PAD_VALIDATED unset · evaluation.accepted=false · deployment.approved=false</div>
          <div className="text-amber-200/90">Demo preview is in-memory only; attendance DB writes are disabled.</div>
        </div>
      </div>

      <div className="text-slate-900"><ModelBanner onStatus={setReady} /></div>
      {error && <div className="rounded-xl border border-red-400/30 bg-red-500/10 p-3 text-sm text-red-100">{error}</div>}
      {cam.error && <div className="rounded-xl border border-red-400/30 bg-red-500/10 p-3 text-sm text-red-100">{cam.error}</div>}

      <div className="grid gap-5 xl:grid-cols-[1.35fr_1fr]">
        <div className="rounded-xl border border-white/10 bg-white/[0.04] p-4 shadow-sm">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-sm font-medium text-white">Live camera</div>
              <div className="text-xs text-slate-400">Browser camera frames are analyzed by the local backend pipeline.</div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select aria-label="Camera" className="rounded-lg border border-white/10 bg-slate-900/70 px-3 py-2 text-sm" value={cam.deviceId} onChange={e => cam.setDeviceId(e.target.value)}>
                <option value="">Default camera</option>
                {cam.devices.map(d => <option key={d.deviceId} value={d.deviceId}>{d.label || 'Camera'}</option>)}
              </select>
              {!cam.on ? <button onClick={cam.start} className="rounded-lg bg-violet-500 px-4 py-2 text-sm font-medium text-white hover:bg-violet-400">Start camera</button>
                : <button onClick={cam.stop} className="rounded-lg border border-white/10 px-4 py-2 text-sm hover:bg-white/5">Stop</button>}
              <button onClick={scan} disabled={!cam.on || !ready || busy} className="rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-400 disabled:opacity-40">{busy ? 'Scanning…' : 'Scan frame'}</button>
              <label className="flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={auto} disabled={!cam.on || !ready} onChange={e => setAuto(e.target.checked)} /> Auto 1.8s</label>
            </div>
          </div>
          <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-black">
            <video ref={cam.videoRef} className="aspect-video w-full object-contain" muted playsInline />
            <canvas ref={overlayRef} className="pointer-events-none absolute inset-0 h-full w-full" />
            <canvas ref={cam.canvasRef} className="hidden" />
            {!cam.on && <div className="absolute inset-0 flex items-center justify-center text-sm text-slate-400">Camera is off. Start camera to run the live demo.</div>}
            <div className="absolute left-3 top-3 rounded-full border border-white/10 bg-black/50 px-3 py-1 text-xs text-slate-200">{cam.on ? 'Camera live' : 'Camera idle'} · {ready ? 'Models ready' : 'Models unavailable'}</div>
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-4">
            <Stat label="Face count" value={result ? String(result.face_count ?? 0) : '—'} sub={result?.status || 'no scan yet'} />
            <Stat label="Detector" value={result?.detector_version ? 'YuNet' : '—'} sub={result?.detector_version || 'No scan yet'} />
            <Stat label="Embedder" value={result?.model_version ? 'SFace' : '—'} sub={result?.model_version || 'No scan yet'} />
            <Stat label="Attendance DB" value="NOT WRITTEN" sub="demo preview is in-memory" tone="amber" />
          </div>
        </div>

        <div className="space-y-4">
          <div className={`rounded-2xl border p-5 ${toneClasses[decision.tone]}`}>
            <div className="text-[11px] uppercase tracking-[0.18em] opacity-80">Decision</div>
            <div className="mt-2 text-xl font-semibold">{decision.title}</div>
            <p className="mt-2 text-sm opacity-90">{decision.detail}</p>
            <div className="mt-3 flex flex-wrap gap-2 text-xs">
              <span className="rounded-full border border-white/15 px-2 py-1">state: {decision.state}</span>
              <span className="rounded-full border border-white/15 px-2 py-1">PAD validated: false</span>
              <span className="rounded-full border border-white/15 px-2 py-1">auto attendance: disabled</span>
            </div>
          </div>

          <div className="rounded-xl border border-white/10 bg-white/[0.04] p-5">
            <div className="flex items-center justify-between"><div className="text-sm font-medium text-white">PAD (real ONNX inference)</div><span className={`rounded-full px-2 py-1 text-xs ${padTone==='emerald'?'bg-emerald-500/15 text-emerald-200':padTone==='red'?'bg-red-500/15 text-red-200':'bg-amber-500/15 text-amber-200'}`}>{pad.advisory_label || 'NO SCORE'}</span></div>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <Stat label="Bona fide score" value={pct(pad.bona_fide_score)} sub="class 0 (real)" tone="emerald" />
              <Stat label="Spoof score" value={pct(pad.spoof_score)} sub="class 1 (spoof)" tone="red" />
            </div>
            <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs text-slate-300">
              <div>Model: <span className="text-slate-100">{pad.model_version || '—'}</span></div>
              <div>Raw output: <span className="font-mono text-slate-100">{pad.raw_output ? `[${pad.raw_output.map((v:number)=>Number(v).toFixed(4)).join(', ')}]` : '—'}</span></div>
              <div>Status: <span className="text-slate-100">{pad.status || result?.liveness_status || '—'}</span></div>
              <div>Validated: <span className="text-amber-300">false (unvalidated)</span></div>
              <div>Advisory thresholds: <span className="text-slate-100">real≥{pad.thresholds_reference?.real_gte ?? '—'} spoof≤{pad.thresholds_reference?.spoof_lte ?? '—'}</span></div>
              <div>Eval/approval: <span className="text-slate-100">{String(pad.evaluation_accepted)}/{String(pad.deployment_approved)}</span></div>
            </div>
            <p className="mt-3 text-xs text-amber-200/90">{pad.message || 'No PAD score yet.'}</p>
          </div>

          <div className="rounded-xl border border-white/10 bg-white/[0.04] p-5">
            <div className="text-sm font-medium text-white">Identity match</div>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <Stat label="Predicted identity" value={result?.student?.name || (result?.status === 'recognized' ? result?.identity_key : 'Unknown')} sub={result?.student?.college_id || result?.identity_key || 'no match'} tone={result?.status==='recognized'?'emerald':'slate'} />
              <Stat label="Match score" value={num(result?.match_score)} sub={`threshold ${num(result?.threshold ?? match?.threshold)}`} tone={result?.status==='recognized'?'emerald':'amber'} />
            </div>
            <div className="mt-3 text-xs text-slate-300">Status: <span className="text-slate-100">{result?.status || '—'}</span> · Face quality: <span className="text-slate-100">{result?.quality_status || '—'}</span></div>
            {face?.quality_reason && <div className="mt-2 text-xs text-amber-200">{face.quality_reason}</div>}
            {match?.candidates?.length > 0 && <div className="mt-3">
              <div className="text-[11px] uppercase tracking-[0.16em] text-slate-400">Top candidates</div>
              <div className="mt-2 space-y-1">{match.candidates.map((c: any) => <div key={c.identity_key} className="flex justify-between rounded-lg bg-white/5 px-2 py-1 text-xs"><span className="font-mono text-slate-200">{c.identity_key}</span><span className="text-slate-300">{num(c.score, 4)}</span></div>)}</div>
            </div>}
          </div>
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1fr_1.2fr]">
        <div className="rounded-xl border border-white/10 bg-white/[0.04] p-5">
          <div className="text-sm font-medium text-white">Attendance preview action</div>
          <p className="mt-2 text-sm text-slate-300">This demo records a <span className="text-violet-200">preview decision only</span> in memory. It never inserts into the real attendance database.</p>
          <div className="mt-4 rounded-2xl border border-amber-400/20 bg-amber-500/10 p-4 text-sm text-amber-100">
            <div className="font-medium">Result: BLOCKED (by design)</div>
            <div className="mt-1 text-amber-200/90">{result?.demo_decision?.message || 'Run a scan. Attendance eligibility remains blocked while PAD is unvalidated.'}</div>
            {result?.demo_decision?.blocked_reasons?.length > 0 && <div className="mt-2 text-xs">Blocked reasons: {result.demo_decision.blocked_reasons.join(', ')}</div>}
          </div>
          <div className="mt-4 flex gap-2">
            <button onClick={loadPreview} className="rounded-lg border border-white/10 px-3 py-2 text-sm hover:bg-white/5">Refresh preview log</button>
            <button onClick={async () => { await RecognitionAPI.demoPreviewReset(); loadPreview() }} className="rounded-lg border border-white/10 px-3 py-2 text-sm hover:bg-white/5">Reset in-memory log</button>
          </div>
          <div className="mt-4 text-xs text-slate-400">Summary: {summary ? `${summary.count} previews, ${summary.blocked} blocked, ${summary.present_preview} present-preview (should remain 0 while unvalidated)` : '—'}</div>
        </div>

        <div className="rounded-xl border border-white/10 bg-white/[0.04] p-5">
          <div className="text-sm font-medium text-white">Demo preview log (in-memory, non-persistent)</div>
          <div className="mt-3 overflow-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400"><tr><th className="py-2 pr-2">Time</th><th className="py-2 pr-2">Identity</th><th className="py-2 pr-2">Match</th><th className="py-2 pr-2">PAD</th><th className="py-2 pr-2">Preview</th></tr></thead>
              <tbody className="divide-y divide-white/5">
                {previewRows.map((r: any) => <tr key={r.id}>
                  <td className="py-2 pr-2 text-slate-300">{(r.created_at || '').replace('T',' ').slice(11,19)}</td>
                  <td className="py-2 pr-2">{r.student?.college_id || r.identity_key || 'unknown'}</td>
                  <td className="py-2 pr-2">{num(r.match_score)}</td>
                  <td className="py-2 pr-2">{r.pad_advisory?.advisory_label || r.liveness_status || '—'}</td>
                  <td className="py-2 pr-2"><span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-amber-200">{r.preview_status}</span></td>
                </tr>)}
                {previewRows.length === 0 && <tr><td colSpan={5} className="py-6 text-center text-slate-500">No preview rows yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  </div>
}
