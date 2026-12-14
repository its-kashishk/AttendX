# Security Notes (Phase 3 genuine pipeline)

## Configuration and secrets
- Settings are loaded from environment variables and `backend\.env` (`app/core/config.py`). `.env` is git-ignored; `.env.example` holds placeholders only.
- The backend **refuses to start** if `SECRET_KEY` is missing, shorter than 32 characters, or a known default (including the one in older versions). `python -m app.cli init-env` generates a random one; its value is never printed.
- Token lifetime: `ACCESS_TOKEN_EXPIRE_MINUTES` (default 120, allowed 5–1440).
- `python -m app.cli check` warns if an account still uses a password published by the old seed script (`admin@college.edu`, `faculty1@…`, `faculty2@…`). **If you used the old project, change those passwords now.**

## Authentication
- bcrypt hashing. New passwords: ≥10 chars with upper, lower, digit, symbol, ≤72 bytes (bcrypt's limit; longer passwords are rejected, not truncated). Existing hashes still verify.
- JWT contains user id, token version, unique id, issue/expiry (timezone-aware).
- Logout revokes that token; password change, password reset, role change and deactivation increment `token_version`, which invalidates all of the user's tokens immediately.
- Login rate limit: 5 failures per email or client address in 15 minutes → HTTP 429 with `Retry-After`. Counters are in memory (single local process) and reset when the backend restarts.
- Responses never include password hashes; audit entries never include passwords or tokens.

## Authorization (enforced in the backend)
| Role | May |
|---|---|
| admin | everything: users, courses, sections, assignments, students, settings, all sessions/records/audit |
| faculty | read sessions, students and attendance of their assigned (course, section) pairs; create sessions only for assigned pairs; start/end/cancel, mark/correct attendance and review CCTV suggestions **only for sessions they own**; export only their scope; see only their own audit entries |
| student | own profile, own attendance and percentage only; nothing else |

Resources outside the caller's scope return 404 (existence is not disclosed); role-level prohibitions return 403; missing/invalid/revoked tokens return 401. Implementation: `app/services/scope.py`, `app/auth/security.py`; covered by `tests/test_authorization.py`.

## Recognition safety

The runtime uses genuine OpenCV Zoo **YuNet** (detection) and **SFace** (128-D embedding) models from `ml_engine/checkpoints`, verified by SHA-256. There is **no fallback or random embedder**. If a model is missing, unreadable or fails inference, the pipeline raises `ModelUnavailableError`, the backend returns `503 model_unavailable`, and the UI disables biometric actions. Enrollment and recognition use the same model version and dimension; templates from other versions are ignored and reported as incompatible.

Automatic attendance is written only when one central eligibility check passes: genuine model loaded, a **valid hash-bound calibration artifact** matches the active SFace model and live threshold, exactly one good-quality face is `recognized` above threshold, liveness is `LIVE` from a **validated** PAD model, the session is active and owned by the caller, the student is active and in the section, and no duplicate exists. Any failure returns an explicit reason code. Missing/invalid calibration ⇒ `CALIBRATION_UNAVAILABLE`/`CALIBRATION_INVALID`; the supplied PAD artifact is unvalidated and never returns `LIVE`. Heuristics and motion challenges cannot authorize attendance. The threshold can only be changed by an administrator, within 0.30–0.95, and the change is audited (changing it invalidates calibration).

HTTP hardening: baseline security headers, a declared-body ceiling (`MAX_REQUEST_SIZE_MB`), strict camera-source validation (blocks cloud-metadata/link-local/reserved, loopback off by default, optional host allowlist, bounded timeouts) and CCTV container magic-byte sniffing. See `docs/SECURITY_AUDIT_PHASE3.md`.

## Privacy and biometric data
- Face images are converted to templates; the original images are not stored. Templates are never returned by any API (`FaceTemplate.embedding` is not in any response model).
- Unknown/ambiguous detections may be logged as **metadata only** (status, score, threshold, quality/liveness labels, model version, sanitized camera source, timestamp). No image, crop, embedding or candidate identity is stored. Cooldown and retention purge are configurable (`UNKNOWN_FACE_COOLDOWN_SECONDS`, `UNKNOWN_FACE_RETENTION_DAYS`).
- Camera source URLs are validated and sanitized; embedded credentials are stripped before logging.
- Uploaded CCTV/replay videos are saved under a random name and deleted right after processing (also on failure).
- Explicit deletion: `DELETE /api/students/{id}/face-templates` (admin, reason required, audited). Attendance records are kept.
- Audit log never stores passwords, tokens, images or embeddings (`audit_service` also strips such keys).

### Retention and deletion design
Nothing is deleted automatically except where noted. Proposed policy, to be approved by the institution:

| Data | Proposed retention | Deletion trigger / method |
|---|---|---|
| Face templates | while enrolled | consent withdrawn, student leaves, model replaced → admin delete endpoint |
| Unknown-face events | 30 days (configurable) | CLI `purge-unknown-faces` / `DELETE /api/unknown-faces/purge` |
| Uploaded videos | minutes (processing only) | automatic, already implemented |
| Attendance records | per academic policy (e.g. academic year + audit period) | admin export, then database maintenance |
| Audit log | longer than attendance; restricted access | archive/export; never edited |
| Backups | short rotation (e.g. 30 days) | delete old files in `backend\backups` |
| Revoked-token rows | until natural expiry | removed automatically at next logout |

## Known limitations
- No HTTPS (local `http://localhost` only). Do not expose the ports to a network without a TLS reverse proxy.
- Backups and the SQLite file are **not encrypted**; protect the folder with Windows BitLocker/permissions.
- The audit log is append-only by convention (no edit/delete API) but is not cryptographically tamper-evident.
- Rate limiting is per process and in memory.
- Section membership is the student's *current* section; historical section changes are not tracked.
- No automated dependency/vulnerability scan has been run.
