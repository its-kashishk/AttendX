# API Docs

Base: http://localhost:8000

Swagger: http://localhost:8000/docs

Auth: POST /api/auth/login {email,password} → {access_token}
Use Authorization: Bearer <token> for all protected routes.

## Authentication and users
- POST /api/auth/login, POST /api/auth/logout, GET /api/auth/me
- POST /api/auth/change-password
- GET/POST/PATCH /api/users/, POST /api/users/{id}/deactivate|activate|reset-password (admin)

## Students and enrollment
- GET /api/students/ — search/filter (staff)
- POST /api/students/, PUT /api/students/{id}, POST /api/students/{id}/deactivate|reactivate
- POST /api/students/{id}/enroll `{images:[data-URL or base64]}` — genuine model required.
  Accepts 3–10 images, validates each independently and returns:
  `{templates, accepted, rejected, results:[{image, status, reason, detector_confidence, quality}]}`.
  Near-duplicate images (>0.995 similarity) are rejected; templates are replaced atomically.
- GET /api/students/{id}/enrollment-status
- DELETE /api/students/{id}/face-templates — admin, reason required, audited

## Sessions, courses and assignments
- GET/POST /api/sessions/, POST /api/sessions/{id}/start|end|cancel
- GET/POST/PATCH/DELETE /api/courses/
- GET/POST /api/sections/, GET/POST/DELETE /api/assignments/

## Recognition
- GET /api/recognition/status — model readiness, PAD state, calibration state,
  automatic-attendance flag and template compatibility
  (`{templates:{total, compatible, incompatible}}`).
  Includes `threshold`, `calibration:{state, valid, reason_code, reason, threshold}` and
  `automatic_attendance_enabled`, which is true only with valid calibration **and** a
  validated PAD model. Returns `status: model_unavailable` (and the UI disables biometric
  actions) when a genuine YuNet/SFace model is not loaded.
- POST /api/recognition/recognize `{image, session_id?}` — runs detection → alignment →
  quality → embedding → matching. Returns `recognized` / `unknown` / `ambiguous` /
  `no_face` / `invalid_image`, with `quality_status`, `liveness_status`, `model_version`,
  `match.threshold`, `match_score`, `calibration` and `attendance`.
  Attendance is created only when the genuine model is loaded, a valid calibration artifact
  matches the model/threshold, exactly one good-quality face is recognized above threshold,
  liveness is `LIVE` from a validated PAD model, the session is active and owned by the
  caller, the student is in the roster and no duplicate exists. Otherwise `attendance`
  is `{created:false, reason, reason_code, failed_gates}`. Without a validated PAD,
  `liveness_status` is `PAD_UNAVAILABLE`/`PAD_UNVALIDATED`.
- GET/POST /api/recognition/threshold — admin, bounded 0.30–0.95, audited.

## Unknown faces (metadata-only review queue)
- GET /api/unknown-faces/?status=&skip=&limit= — staff
- GET /api/unknown-faces/stats — totals, last 24h, retention days; `images_stored:false`
- POST /api/unknown-faces/{id}/acknowledge — staff
- DELETE /api/unknown-faces/purge — admin, deletes records past retention

Records never contain an image, embedding or candidate identity. See [PRIVACY.md](PRIVACY.md).

## Cameras
- GET /api/cameras/providers — supported kinds: `webcam`, `esp32`, `rtsp`, `mock`
- POST /api/cameras/probe `{kind, source}` — opens the source, reads one frame and returns
  `{opened, frame_received, frame_size, status}`. No frame is stored or returned.
  Credentials in URLs are stripped from the reported source.

## Attendance
- POST /api/attendance/manual, POST /api/attendance/correct (reason required, audited)
- GET /api/attendance/ — filters: session_id, student_id, from_date, to_date, status, skip, limit
- GET /api/attendance/daily, /monthly, /percentage/{id}, /percentages, /low-attendance
- GET /api/attendance/export/csv|excel|pdf (or the /api/reports/ variants)

## CCTV (four-checkpoint workflow)
- POST /api/cctv/sessions/{id}/checkpoints/schedule
- GET /api/cctv/sessions/{id}/checkpoints
- POST /api/cctv/sessions/{id}/checkpoints/{checkpoint_id}/status|observe
- POST /api/cctv/sessions/{id}/aggregate
- GET /api/cctv/sessions/{id}/suggestions
- POST /api/cctv/sessions/{id}/upload-video — genuine pipeline, PAD-gated; the temporary
  source video is deleted after processing.
- GET /api/cctv/suggestions/pending|history
- POST /api/cctv/suggestions/{id}/review — faculty approval is the only path to a final record.

## Insights, audit and settings
- GET /api/analytics/overview|trends|section-wise|distribution|recent-activity
- GET /api/audit/ — role restricted
- GET/PUT /api/settings/ — admin editable settings (audited)
- GET /api/health — public readiness (includes PAD configuration state and model status)

HTTP failures use FastAPI `detail`. The backend is authoritative for permissions, model
readiness and attendance decisions. An identity candidate is never a finalized record.
