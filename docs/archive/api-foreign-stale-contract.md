# API contract (ARCHIVED — not this application)

> **Archived.** This document describes an older foreign API surface (for example
> `/api/subjects`, `/api/faculty`, a `/suggestions` review flow, multipart
> `/sessions/{id}/recognize`). It does **not** match the current application.
> The current, authoritative API reference is [`../API.md`](../API.md).

Base path `/api`; interactive OpenAPI at `/docs`. All routes below require a bearer token unless explicitly described as public.

- Auth: `POST /auth/login` JSON `{email,password}` → `{access_token,token_type,user}`; `GET /auth/me`; `POST /auth/logout` revokes current token. Access token expires in 60 minutes.
- Students: paginated `GET /students?search=&section_id=&skip=&limit=`; admin `POST /students`, `PATCH /students/{id}`, `POST /students/{id}/deactivate`; admin multipart `POST /students/{id}/enroll` (requires loaded model + `BIOMETRIC_ENCRYPTION_KEY`).
- Academics: `GET/POST /subjects`; `GET/POST /sections`; `GET /faculty`, `POST /users`, `POST /faculty/assignments` (admin only).
- Sessions: `GET/POST /sessions`; `POST /sessions/{id}/status` with `{reason:"ACTIVE"|"COMPLETED"|"CANCELLED"}`. Local times are HH:MM and remain unchanged through persistence.
- Webcam: multipart `POST /sessions/{id}/recognize` (active assigned session required); emits candidate/unknown/model-unavailable. Suggestions always need a faculty decision. External clients cannot assert trusted LIVE/SPOOF results through the suggestion endpoint.
- CCTV observations: `POST /sessions/{id}/cctv/suggestions` JSON `{student_id,observations:[{checkpoint,status,time_offset_seconds}]}`; `status` is PRESENT_OBSERVED, NOT_OBSERVED, or INCONCLUSIVE. Output always stays pending for faculty review.
- CCTV video: authenticated admin/faculty multipart `POST /sessions/{id}/cctv/process-video` with `file` and optional `checkpoint_seconds` form field (comma-separated ordered integer seconds; default `0,600,1200,1800`). Requires a `CCTV_REVIEW` session, YuNet/SFace, and `BIOMETRIC_ENCRYPTION_KEY`. Video limit 250 MB. The temporary source video is removed after processing; metadata, SHA-256 references and per-checkpoint results are kept. Unsupported or corrupt input fails safely. Results are only suggestions; fewer than `CCTV_CHECKPOINTS_REQUIRED` valid checkpoints or fewer than two positive observations cannot suggest presence, and no path infers absence. Real video E2E is not yet verified.
- Attendance: `GET /attendance` filters `session_id,student_id,from_date,to_date,status,skip,limit`; `POST /sessions/{id}/attendance` requires a reason; `POST /attendance/{id}/correct` requires status+reason. Changes are authorized and audited.
- Review: `GET /suggestions?status=PENDING`; `POST /suggestions/{id}/review?decision=APPROVE|REJECT|RECHECK|MANUAL_VERIFY` with `{reason}`. `APPROVE` is refused unless a trusted liveness signal is `LIVE`; this build has no such provider. `MANUAL_VERIFY` requires an independent specific faculty reason (at least 10 characters), records verification provenance, and is the available completion path for uncertain matches.
- Insights/reports: `GET /dashboard`, `/analytics`; authenticated `GET /reports/attendance.csv`, `/reports/attendance.xlsx`, `/reports/attendance.pdf`. Optional filters: `from_date=YYYY-MM-DD`, `to_date=YYYY-MM-DD`, `student_id`, `subject_id`, `section_id`. Report rows are based on completed sessions and do not infer absence from missing attendance. `GET /audit` is role restricted; `GET /attendance/me/summary` student-only; `GET /health` is public readiness status.

HTTP failures use FastAPI `detail`. Backend is authoritative for permissions and attendance. An identity candidate or client-provided score is never a finalized record. Analytics and reports share eligible-session conventions: completed sessions, active students in the session section, unique student-session counting, attended statuses PRESENT/MANUALLY_VERIFIED, explicitly finalized ABSENT only, and no percentage when the denominator is zero. Date-range report percentages use the selected filtered sessions.

## Experimental liveness endpoints

- `POST /api/sessions/{sid}/liveness/challenge` (ADMIN/FACULTY): issues a signed, random, 90-second LEFT/RIGHT image-direction challenge bound to the authenticated user and active session.
- `POST /api/sessions/{sid}/liveness/verify` (multipart; ADMIN/FACULTY): fields `challenge_token` and repeated `frame_files` (5–20 ordered images). Returns `CHALLENGE_RESPONSE_OBSERVED` only when the requested normalized nose landmark displacement is observed. The response may include a one-use `liveness_receipt` for the subsequent recognition request. This is not a liveness verdict and never approves attendance.
- `POST /api/sessions/{sid}/recognize` (multipart): accepts optional `liveness_receipt` in addition to `file`. A valid receipt annotates the pending suggestion with `CHALLENGE_RESPONSE_OBSERVED`, not `LIVE`.

`GET /api/health` reports `presentation_attack_detection` configuration. An absent/incompatible PAD model is reported unavailable. All scores are explicitly unvalidated. CCTV processing is passive and stores PAD status as evidence detail only; it does not convert CCTV observations into `LIVE`.
