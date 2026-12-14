import { useEffect, useState } from 'react'
import { RecognitionAPI } from '../services/api'

/**
 * Shows the real model state.
 *
 * * No genuine model -> biometric features are disabled by the backend.
 * * Model ready but PAD not validated -> recognition works, but automatic
 *   attendance stays off and faculty confirmation is required.
 */
export default function ModelBanner({ onStatus }: { onStatus?: (ready: boolean) => void }) {
  const [s, setS] = useState<any>(null)
  useEffect(() => {
    RecognitionAPI.status().then(r => {
      setS(r.data)
      onStatus?.(r.data.status === 'ready')
    }).catch(() => { })
  }, [])
  if (!s) return null
  if (s.status !== 'ready') {
    return <div role="alert" className="text-sm p-3 rounded-lg border bg-amber-50 border-amber-200 text-amber-900">
      <b>Face recognition model not installed.</b> {s.message}</div>
  }
  const warnings: string[] = []
  if (s.liveness_validated === false && s.message) warnings.push(s.message)
  if (s.pad?.state === 'configured_unvalidated') warnings.push('PAD artifact is loaded (integrity/preprocessing/class mapping verified) and can produce advisory model scores, but evaluation/deployment approval are missing. PAD remains UNVALIDATED and never returns LIVE; automatic attendance stays disabled.')
  if (s.calibration && s.calibration.valid !== true) warnings.push(`Recognition calibration: ${s.calibration.reason_code}. Automatic attendance is disabled until a valid calibration artifact is installed.`)
  if (s.templates?.incompatible > 0) warnings.push(`${s.templates.incompatible} face template(s) were created with a different model version and are ignored. Re-enroll those students.`)
  if (warnings.length === 0) return null
  return <div role="status" className="text-sm p-3 rounded-lg border bg-indigo-50 border-indigo-200 text-indigo-900">
    {warnings.map((w, i) => <div key={i} className={i === 0 ? '' : 'text-xs mt-1'}>{w}</div>)}
  </div>
}
