import { useEffect, useRef, useState } from 'react'

/** getUserMedia wrapper: device selection, permission errors, and guaranteed stop on unmount. */
export function useCamera() {
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [on, setOn] = useState(false)
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([])
  const [deviceId, setDeviceId] = useState('')
  const [error, setError] = useState('')
  const refreshDevices = () => navigator.mediaDevices?.enumerateDevices().then(d => setDevices(d.filter(x => x.kind === 'videoinput'))).catch(() => { })
  const stop = () => { const s = videoRef.current?.srcObject as MediaStream | null; s?.getTracks().forEach(t => t.stop()); if (videoRef.current) videoRef.current.srcObject = null; setOn(false) }
  const start = async () => {
    setError('')
    if (!navigator.mediaDevices?.getUserMedia) { setError('This browser does not allow camera access here. Open the app at http://localhost:5173.'); return }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: deviceId ? { deviceId: { exact: deviceId } } : true })
      if (videoRef.current) { videoRef.current.srcObject = stream; await videoRef.current.play(); setOn(true) }
      refreshDevices()
    } catch (e: any) {
      setError(e?.name === 'NotAllowedError' ? 'Camera permission was denied. Allow it in the browser address bar and try again.'
        : e?.name === 'NotFoundError' ? 'No camera was found.' : e?.name === 'NotReadableError' ? 'The camera is in use by another application.' : `Camera error: ${e?.message}`)
    }
  }
  const capture = (): string | null => {
    const v = videoRef.current, c = canvasRef.current
    if (!v || !c || !on) return null
    c.width = v.videoWidth || 640; c.height = v.videoHeight || 480
    c.getContext('2d')!.drawImage(v, 0, 0, c.width, c.height)
    return c.toDataURL('image/jpeg', 0.85)
  }
  useEffect(() => { refreshDevices(); return stop }, [])
  return { videoRef, canvasRef, on, start, stop, capture, devices, deviceId, setDeviceId, error }
}
