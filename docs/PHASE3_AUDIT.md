# Phase 3 Repository Audit

Date: 2026-12-13. Scope: backend (`backend/app`), ML engine (`ml_engine`), frontend
(`frontend/src`), migrations, tests, scripts, documentation. This is a code and
configuration audit plus targeted tests, not a penetration test or biometric
evaluation.

Severity: **CRITICAL** = attendance/identity can be wrong or biometric data exposed;
**HIGH** = realistic security/availability impact; **MEDIUM** = defence-in-depth or
operational gap; **LOW** = hygiene.

Status values: **FIXED** (code changed this pass), **MITIGATED** (fail-closed
behaviour added), **OPEN** (documented, requires data/hardware/decision), **ACCEPTED**
(known limitation).

## Summary

| # | Finding | Severity | Status |
|---|---|---|---|
| A1 | Supplied PAD artifact has no provenance, preprocessing or class mapping; filename alone was the only signal | CRITICAL | RESOLVED for provenance/preprocessing/mapping (byte-identical FaceNox v1.0.0 + exact parity); evaluation/approval remain BLOCKED, fail-closed manifest, no scores, no LIVE |
| A2 | Automatic attendance could rely on PAD alone; no recognition-calibration artifact or gate existed | CRITICAL | FIXED: hash-bound calibration validator + eligibility gate |
| A3 | PAD adapter loaded any ONNX file named by the manifest without hash/IO validation and used OpenCV DNN | HIGH | FIXED: SHA-256 + ONNX Runtime IO validation + verified-spec gate |
| A4 | Camera URL validation accepted arbitrary hosts, including cloud-metadata/link-local/loopback targets | HIGH | FIXED: scheme/port/host checks, metadata/link-local deny, optional allowlist, loopback off by default |
| A5 | CCTV video upload trusted the filename extension when deciding what to decode | HIGH | FIXED: container magic sniffing (MP4/MOV/AVI/MKV/WebM) before streaming to disk |
| A6 | No baseline security headers or request-body ceiling | MEDIUM | FIXED: security headers/CSP for API + 64 MB declared-body limit |
| A7 | Attendance eligibility logic was inline in the recognition route; reason codes were coarse | MEDIUM | FIXED: single `attendance_eligibility.evaluate()` with explicit codes |
| A8 | Recognition status advertised PAD state but not calibration state; UI could not explain why auto-attendance was off | MEDIUM | FIXED: `/api/recognition/status` and recognition results include calibration |
| A9 | PAD preprocessing existed only inline in the backend adapter (duplicated by any future tool) | MEDIUM | FIXED: `ml_engine/anti_spoofing/preprocess.py` is the single implementation |
| A10 | PAD/calibration/eligibility had no automated tests | MEDIUM | FIXED: 4 new backend test modules + ML preprocess/camera tests |
| A11 | `onnx` inspection dependency was not declared | LOW | FIXED: `backend/requirements-dev.txt`; runtime stays lean |
| A12 | Frontend lint script had no ESLint dependency | LOW | FIXED earlier: ESLint 8 + config; `npm run lint` passes |
| A13 | Deprecation warnings (`on_event`, `datetime.utcnow`) | LOW | OPEN: works on pinned versions; migrate before FastAPI/Python major upgrades |
| A14 | Production bundle >500 kB warning | LOW | OPEN: Vite chunk warning only; no functional impact |
| A15 | Real ESP32-CAM/CCTV hardware and a consented PAD/recognition dataset were unavailable | CRITICAL for claims | OPEN/BLOCKED: no hardware or accuracy claims are made |

## Phase 3 deliverable status (required labels)

| Deliverable | Label | Why |
|---|---|---|
| Repository/security audit and DB migration check | **VERIFIED** | Inspected code, exercised the migration chain on a copy and a fresh DB, and ran the suites; real DB untouched at `0003_unknown_faces`. |
| ONNX artifact structural inspection | **VERIFIED** | Hash, IR/opset, graph, IO, initializers, provenance, preprocessing and class mapping are established; raw synthetic outputs remain structural-only. Accuracy is **not** established. |
| PAD integration (loader, hash/IO/spec gates) | **IMPLEMENTED** | ONNX Runtime adapter + strict manifest + hash-bound validation artifact; tests cover hash mismatch, IO checks, bad outputs and the unvalidated gate. |
| PAD validation / activation | **BLOCKED** | Provenance/preprocessing/mapping are verified, but no consented local evaluation, no `pad_validation.json` and no deployment approval. The model must not produce `LIVE`. |
| Recognition calibration validator | **IMPLEMENTED** | Hash/report/model/threshold/approval checks and HMAC option; tests pass. |
| Installed production calibration artifact | **BLOCKED** | Requires a real consented, identity-disjoint evaluation and institutional approval. |
| Central automatic-attendance eligibility | **VERIFIED** | One function with explicit reason codes; every gate tested, route returns advisory results. |
| Security hardening (headers, body limit, SSRF, upload sniffing) | **IMPLEMENTED** | Code and camera-source tests implemented; not a live penetration test. |
| Real hardware (ESP32-CAM/CCTV) verification | **BLOCKED** | No hardware or site network available; mock provider only. |
| Recognition/PAD accuracy claims | **NOT IMPLEMENTED** | No consented dataset; no metric is claimed. |
| Automatic webcam attendance in this deployment | **NOT IMPLEMENTED (by design)** | Correct fail-closed outcome until calibration + validated PAD exist. Manual/faculty-approved CCTV attendance remains available. |

## What was verified in the existing implementation

- Genuine YuNet → five-landmark alignment → SFace 128-D path; missing/corrupt models
  raise `ModelUnavailableError`; no random/fallback embeddings (`ml_engine/tests`).
- Enrollment requires 3–10 images, reports each image, rejects duplicates and replaces
  templates atomically; templates are filtered by model version and dimension.
- Recognition rejects unknown and near-tie ambiguous matches; PAD policy cannot return
  `LIVE` without a validated model; attendance writes have a DB uniqueness constraint.
- RBAC: student/faculty/admin boundaries and section ownership are covered by
  `backend/tests/test_authorization.py`; JWT expiry/revocation and login throttling are
  implemented (`app/auth/security.py`, `app/services/rate_limit.py`).
- Unknown-face logging stores metadata only, is session-scoped, deduplicated and
  retention-purged (`backend/tests/test_unknown_faces.py`).
- Migrations are linear: `0001_baseline → 0002_phase2 → 0003_unknown_faces`, exercised
  on a fresh temp DB for every backend test. The real DB was upgraded after a backup
  (see `DATABASE_MIGRATION_GUIDE.md`).
- CCTV suggestions require faculty review; the review endpoint is the only path from a
  suggestion to attendance.

## Duplicate / inconsistent code

- No duplicate SFace/YuNet inference implementation was found; `services/ml_runtime.py`
  is the single backend entry point.
- PAD preprocessing was duplicated between the adapter and any inspection tool; now
  centralised in `ml_engine/anti_spoofing/preprocess.py`.
- Model versions are stable identifiers persisted on templates. Incompatible counts are
  surfaced by `/api/recognition/status`; incompatible vectors are never compared.
- Old `docs/api (2).md` described a different application and was archived under
  `docs/archive/` with a warning.

## Security gates examined

| Gate | Result |
|---|---|
| JWT signature, expiry, revocation (`jti`), token version | Implemented; expiry/revocation paths tested |
| Password hashing | bcrypt cost 12 (tests 4); >72-byte passwords rejected rather than truncated |
| Login throttling | Per-email and per-IP failure counters with lockout |
| RBAC / ownership | `require_admin` / `require_staff` / section-scope helpers; authorization tests pass |
| CORS | Explicit origin list; credentials disabled (bearer tokens) |
| Uploads | Size limit + extension allowlist + new magic-byte check; files deleted after processing |
| Camera SSRF | Metadata/link-local/unspecified/multicast/reserved blocked; loopback off by default; optional allowlist; bounded open/read timeouts |
| Biometric privacy | Templates are binary embeddings; unknown-face log stores metadata only; no images/crops/embeddings in that log |
| Error messages | PAD failures are explicit and never converted into success |

Residual risks: DNS rebinding for an allowlisted hostname, staff-initiated probes to
private LAN addresses (intentional for ESP32/CCTV), and the absence of a WAF/reverse
proxy. Deploy behind TLS and restrict network access; see `SECURITY_AUDIT_PHASE3.md`.

## Tests and checks executed

```
backend:  ..\venv\Scripts\python.exe -m pytest tests -q
ml:       .\venv\Scripts\python.exe -m pytest ml_engine\tests -q
frontend: cd frontend && npm run typecheck && npm run lint && npm run build
```

Results are recorded in `PROJECT_STATUS.md` and `docs/TESTING.md`. A compile pass
(`compileall`) is run for `backend/app`, `backend/migrations` and `ml_engine`.

## Audit conclusion

The identity pipeline and attendance integrity controls are genuine and fail closed.
The supplied PAD artifact is byte-identical to the FaceNox v1.0.0 FP32 release, and its
inference preprocessing and class mapping are verified with exact parity tests. It has not
been evaluated locally and is not deployment-approved, so it remains behind a fail-closed
gate: loaded, hash-checked and shape-checked, but it produces no scores until evaluation is
accepted and can never by itself mark attendance. Automatic attendance also requires a
separate, hash-bound recognition-calibration artifact and a valid PAD validation artifact
that do not exist for this deployment. Manual and faculty-approved CCTV workflows remain
available.
