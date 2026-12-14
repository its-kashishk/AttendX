# Hardware Support and On-Site Verification

Status: the provider **adapters** are implemented and unit-tested; real ESP32-CAM and CCTV
hardware is **not available in this repository**, so no device claim is verified here.
This document lists what is supported, how to validate it on site, and the failure modes.

## Supported camera kinds

`GET /api/cameras/providers` returns the catalogue:

| Kind | Source form | Transport | Typical use |
|---|---|---|---|
| `webcam` | integer index, e.g. `0` | local USB/built-in | faculty desk |
| `esp32` | `http://HOST/stream` | MJPEG over HTTP | ESP32-CAM module |
| `rtsp` | `rtsp://HOST:554/path` | RTSP/RTMP | IP/CCTV camera or NVR |
| `mock` | any | synthetic frames | tests/demos only |

All remote kinds go through `ml_engine/camera/provider.py` `validate_source()` before a
connection is attempted (see `SECURITY_AUDIT_PHASE3.md` §6).

## Pre-flight checks

1. **Network reachability**: `ping HOST` / `Test-NetConnection HOST -Port 554`.
2. **Probe from the app** (staff token, no frame is stored):
   ```powershell
   curl -X POST http://localhost:8000/api/cameras/probe `
     -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" `
     -d '{"kind":"rtsp","source":"rtsp://camera.local:554/live"}'
   ```
   Expect `opened: true` and `frame_received: true`. `status` and errors do not include
   credentials (they are stripped).
3. **Allowlist (recommended)**: set `CAMERA_ALLOWED_HOSTS=camera.local,nvr.local` in
   `backend/.env` so only known hosts are accepted. Leave `CAMERA_ALLOW_LOOPBACK` unset
   except for local tests.

## ESP32-CAM notes

- Flash a sketch that serves an MJPEG stream at a stable path (e.g. `/stream`) and pin the
  device to a fixed LAN IP/DHCP reservation.
- Use `http://<ip>/stream` (the adapter also accepts a still-image URL and retries).
- Expect low frame rate and variable latency; recognition runs on sampled frames, not
  every frame. Keep the device on an isolated camera VLAN with no internet egress.
- Give the device a unique hostname/label; do not reuse credentials across devices.

## RTSP/CCTV notes

- Prefer a read-only stream account with a strong, unique password; put credentials in the
  URL only over a trusted network, or terminate RTSP on an NVR/proxy.
- Confirm the stream codec/profile is decodable by the bundled FFmpeg build
  (H.264 baseline/main is the safe default).
- CCTV observations are **suggestions**; only faculty review creates attendance
  (`POST /api/cctv/suggestions/{id}/review`). PAD still gates any `PRESENT` observation.
- Ensure signage/notice/authorization and a retention policy exist before recording.

## On-site acceptance checklist

- [ ] `/api/cameras/probe` succeeds for each device from the server host.
- [ ] A live session recognises an enrolled, consented student (advisory result).
- [ ] Unknown/ambiguous faces never select a student and appear in the metadata-only queue.
- [ ] Duplicate manual attendance is blocked; manual correction is audited.
- [ ] CCTV video upload (MP4/MOV/AVI/MKV/WebM) processes and produces suggestions.
- [ ] Only faculty approval creates a CCTV attendance record.
- [ ] The device drops/reconnects without crashing or hanging a worker (bounded timeouts).
- [ ] No image/crop/embedding is written to disk or returned by any endpoint.

## Known limitations

- No hardware-in-the-loop automated test exists; the mock provider is what CI exercises.
- Throughput depends on camera resolution, CPU and how often frames are sampled.
- The current build is single-process; use the documented timeout/backoff behaviour and,
  before multi-worker scaling, move rate-limit and consume state to a shared store.
