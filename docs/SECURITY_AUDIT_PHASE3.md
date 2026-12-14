# Phase 3 Security Audit

Date: 2026-12-13. This is a code/configuration review plus the automated tests in
`backend/tests/` and `ml_engine/tests/`. It is **not** a penetration test of a live
deployment, and no real ESP32-CAM/CCTV feed or production proxy was available.

Severity: **CRITICAL** — attendance integrity or biometric exposure; **HIGH** — realistic
security/availability impact; **MEDIUM** — defence-in-depth/operational gap; **LOW** —
hygiene. Status: **FIXED** (changed in this pass), **MITIGATED** (fail-closed control
added), **OPEN** (documented, needs data/hardware/decision), **ACCEPTED** (known limit).

## 1. Findings and disposition

| # | Finding | Sev | Status |
|---|---|---|---|
| S1 | Supplied `pad_model.onnx` had no provenance, preprocessing or class mapping, yet was named "pad" | CRITICAL | MITIGATED — strict sidecar manifest; hash/IO validation; no scores; never `LIVE` |
| S2 | A recognised face could be written as attendance without any calibrated recognition threshold or approved PAD | CRITICAL | FIXED — hash-bound calibration validator + single eligibility gate |
| S3 | PAD adapter had no artifact hash pinning and lacked strict IO/name/dtype/shape validation | HIGH | FIXED — SHA-256 pin + ONNX Runtime IO validation before scoring |
| S4 | Camera source validation accepted arbitrary schemes/hosts, including cloud-metadata, link-local and loopback targets (SSRF / local-network probing) | HIGH | FIXED — scheme/port/host checks, metadata/link-local/reserved deny-list, optional allowlist, loopback off by default |
| S5 | CCTV upload trusted the filename extension; a renamed arbitrary file could reach the video decoder | HIGH | FIXED — container magic-byte sniffing (MP4/MOV/AVI/MKV/WebM) before streaming to disk |
| S6 | No baseline HTTP security headers or global body-size ceiling | MEDIUM | FIXED — `SecurityHeadersMiddleware` + `RequestSizeLimitMiddleware` |
| S7 | Attendance gates were inline in the route with coarse reasons, so callers/UI could disagree | MEDIUM | FIXED — `attendance_eligibility.evaluate()` returns explicit reason codes |
| S8 | Network camera open/read had no bounded timeout, so a dead/hostile endpoint could pin a worker | MEDIUM | FIXED — bounded FFmpeg open/read timeouts (env-tunable, clamped) |
| S9 | PAD preprocessing was inline/duplicated, inviting divergent inference paths | MEDIUM | FIXED — one spec-driven `ml_engine/anti_spoofing/preprocess.py` |
| S10 | Login throttling, token revocation and biometric retention were untested in this pass? | — | Verified existing: throttling, `jti` revocation, token version, metadata-only unknown-face log |
| S11 | No `onnx` declared for the offline inspection script | LOW | FIXED — `backend/requirements-dev.txt` (runtime stays lean) |
| S12 | Deprecation warnings (`on_event`, `datetime.utcnow`) remain | LOW | OPEN — works on pinned versions; migrate before major upgrades |
| S13 | DNS rebinding can defeat a hostname allowlist; staff can intentionally probe private LAN addresses (needed for ESP32/CCTV) | MEDIUM | ACCEPTED — restrict network egress and deploy behind a trusted proxy; see §6 |
| S14 | No WAF/reverse proxy, no encryption-at-rest for the SQLite biometric blobs | HIGH (deployment) | OPEN — deployment prerequisite, see `DEPLOYMENT.md` and `security.md` |
| S15 | In-memory rate limiter and liveness-receipt consume state are per-process | MEDIUM | OPEN — use a shared store before multi-worker/horizontal scaling |
| S16 | No consented PAD/recognition evaluation dataset or real cameras | CRITICAL for claims | OPEN/BLOCKED — no accuracy/liveness claims are made |

## 2. Attendance integrity (the most important control)

Automatic webcam attendance is written only when **all** of the following hold, evaluated
in one place (`backend/app/services/attendance_eligibility.py`):

1. Genuine YuNet/SFace model loaded.
2. A calibration artifact is `valid` for the **active** SFace version, checksum,
   embedding dimension and the **live** persisted threshold, with a matching hashed
   evaluation report and an unexpired approval (`backend/app/services/calibration.py`).
3. Exactly one face; quality `ACCEPTED`.
4. Identity `recognized` (not unknown/ambiguous) at or above the threshold.
5. `liveness_status == "LIVE"`, which the policy layer only returns for a **validated**
   PAD model (`ml_engine/anti_spoofing/liveness.py`).
6. Active session owned by the caller, active student in the session's section.
7. No existing attendance row (DB unique constraint is the final race guard).

Every failed gate produces a stable reason code (`MODEL_UNAVAILABLE`,
`CALIBRATION_UNAVAILABLE`, `CALIBRATION_INVALID`, `SPOOF_SUSPECTED`, `PAD_UNVALIDATED`,
`LOW_MATCH_SCORE`, `DUPLICATE_ATTENDANCE`, …). Manual attendance and faculty-approved
CCTV review do **not** pass through this gate and keep working without PAD/calibration.

Evidence: `test_attendance_eligibility.py`, `test_calibration.py`,
`test_anti_spoofing.py`, `test_unknown_faces.py`, `test_cctv.py`.

## 3. PAD artifact handling

`backend/app/services/anti_spoofing.py`:

- Requires the model **and** a sidecar manifest; missing either ⇒ `PAD_MODEL_UNAVAILABLE`.
- Verifies the artifact's SHA-256 (`af2381b8…42b6`) before creating the ORT session.
- Validates exactly one float input and one float output, their names, dtypes and
  non-batch shapes; a mismatch is a load failure, not a warning.
- Refuses to score unless `preprocessing.verified` and `class_mapping.verified` are true.
- Rejects NaN/inf, wrong output length, out-of-range probabilities and non-normalised
  probability vectors.
- Even a "verified" score is `PAD_SCORE_UNVALIDATED`; `LIVE` additionally needs
  evaluation acceptance, deployment approval and `PAD_VALIDATED=1`.

Current shipped manifest intentionally sets every verification/approval flag false, so the
artifact is loaded and structurally checked but never influences attendance. See
`docs/PAD_MODEL_INSPECTION.md`.

## 4. Authentication and authorization

- JWT HS256 with `sub`, `iat`, `exp`, `jti`, `tv` (token version). Rejected when expired,
  `jti` revoked (logout), token version changed (password change/deactivation), or the
  user is inactive (`backend/app/auth/security.py`).
- `SECRET_KEY` has no usable default; known development secrets and short keys are refused
  at import (`backend/app/core/config.py`). Verified by `test_security_config.py`.
- bcrypt password hashing (cost 12; tests 4); passwords >72 bytes are rejected rather than
  silently truncated.
- Per-email and per-IP login failure counters with lockout (`rate_limit.py`).
- Role/ownership helpers (`require_admin`, `require_staff`, `get_managed_session`, section
  scope) protect mutating endpoints; `test_authorization.py` exercises cross-faculty,
  cross-section and student denial.

## 5. HTTP surface hardening

Added in `backend/app/core/middleware.py` and wired in `backend/app/main.py`:

- `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy:
  no-referrer`, restrictive `Permissions-Policy`, `Cross-Origin-Opener-Policy` and
  `Cross-Origin-Resource-Policy`.
- API/health responses get `Content-Security-Policy: default-src 'none'; frame-ancestors
  'none'; base-uri 'none'` (the SPA is served by Vite/its own host, not this middleware).
- `RequestSizeLimitMiddleware` rejects `POST/PUT/PATCH` with a declared `Content-Length`
  over `MAX_REQUEST_SIZE_MB` (64) with HTTP 413 before a handler runs. Per-endpoint limits
  still apply; CCTV uploads also stream to disk with their own cap and magic-byte check.
- CORS: explicit origin list, credentials disabled (bearer tokens), bounded methods and
  headers.

## 6. Camera sources and SSRF

`ml_engine/camera/provider.py` `validate_source()`:

- `webcam`: numeric index only.
- `esp32`/`rtsp`: scheme in `http/https/rtsp/rtsps/rtmp`, host present, valid port
  1–65535.
- Blocks cloud-metadata hosts/IPs (`169.254.169.254`, `100.100.100.200`, `fd00:ec2::254`,
  `metadata.google.internal`, …), link-local, unspecified, multicast and reserved
  addresses.
- Loopback is denied unless `CAMERA_ALLOW_LOOPBACK=1` (local testing only).
- Optional `CAMERA_ALLOWED_HOSTS` allowlist (comma-separated) restricts hosts further.
- Network opens use bounded `CAMERA_OPEN_TIMEOUT_MS`/`CAMERA_READ_TIMEOUT_MS` (clamped).

Residual risk: a hostname allowlist does not stop DNS rebinding, and staff need to reach
private LAN cameras by design. Mitigate with network egress rules, a trusted DNS resolver,
and a reverse proxy that does not proxy arbitrary internal URLs.

## 7. Biometric privacy

- Enrollment and live frames are processed in memory; only 128-D embeddings + model
  version/dimension are stored. Templates are never returned by any API.
- The unknown-face queue stores non-biometric metadata only (no image, crop, embedding or
  candidate identity), is session-scoped, deduplicated with a cooldown and retention-purged.
- Application/audit logs omit image bytes, passwords, tokens and embeddings.
- Template deletion (`DELETE /api/students/{id}/face-templates`) and unknown-face purging
  are implemented and audited.

Residual risk: SQLite blobs are not encrypted at rest in this build. Use OS/BitLocker
protection and an encrypted backup location; see `security.md`.

## 8. Verified commands

```powershell
cd backend
..\venv\Scripts\python.exe -m pytest tests -q          # 115 passed, 2 skipped
cd ..
.\venv\Scripts\python.exe -m pytest ml_engine\tests -q # 54 passed, 1 skipped
cd frontend
npm run typecheck && npm run lint && npm run build     # all pass
```

## 9. Conclusion

The identity → eligibility → attendance path fails closed and is covered by automated
tests. The supplied PAD artifact remains **unvalidated** and cannot create attendance.
Recognised faces are advisory until a real calibration artifact is installed and a PAD
model is validated. Remaining work is operational (TLS/proxy, encryption at rest, shared
rate-limit/consume state) and evidence-based (consented datasets, real hardware).
