# Phase 3 - Genuine Face Pipeline and Repository Audit

## Status
- **Implementation status:** Implemented for core local face pipeline (per repository evidence).
- **Verification status:** Mixed - automated tests/builds reported passing; hardware/browser/real PAD evaluation/calibration not verified.
- **Phase audit labels:** See `docs/PHASE3_AUDIT.md` (VERIFIED / IMPLEMENTED / PARTIALLY VERIFIED / BLOCKED / NOT IMPLEMENTED).

## Objective and scope
Phase 3 replaced fallback/demo-only recognition behavior with a genuine, fail-closed face pipeline and hardened the surrounding attendance/biometric controls. Scope included detection, alignment, quality, embedding, matching, unknown-face handling, camera provider abstraction, PAD gating, calibration gating, and repository/security audit.

## Requirements and expected outcomes
(From `PROJECT_STATUS.md` and `docs/PHASE3_AUDIT.md`)
- Genuine OpenCV Zoo YuNet detection + SFace embeddings (no fallback/random embedder).
- 5-point alignment and 112x112 crop; quality gating.
- Version-pinned templates; unknown/ambiguous rejection.
- PAD fail-closed (no LIVE without validated PAD).
- Calibration artifact gate required for automatic attendance.
- Unknown-face metadata-only logging with retention/purge.
- Camera provider abstraction/probe for webcam/ESP32/RTSP/mock.
- Audit/security documentation and tests.

## Initial project state
After Phase 2, backend/security were hardened but genuine model integration/PAD validation were incomplete or deferred. Phase 1/2 evidence indicated fallback/demo risks and unvalidated liveness.

## Implementation and architectural decisions
Evidence-based summary (see `PHASE3_AUDIT.md`, `PROJECT_STATUS.md`, `ml-pipeline.md`):
- **Fail-closed ML runtime:** genuine YuNet + SFace only; missing/broken model -> `model_unavailable`/503.
- **Pipeline:** detect (YuNet) -> landmarks/align (5-point affine, 112x112) -> quality gate -> SFace 128-D L2-normalized embedding -> cosine best-template matching with threshold + ambiguity margin.
- **Templates:** version-pinned by model version/dimension; incompatible templates ignored.
- **Unknown/ambiguous handling:** never selects student / never creates attendance.
- **PAD policy:** manifest-driven ONNX adapter + policy; unvalidated/missing PAD cannot return LIVE.
- **Calibration gate:** hash-bound recognition calibration artifact required for automatic attendance.
- **Attendance eligibility:** single gate combining model/calibration/quality/identity/PAD/session/roster/duplicate checks.
- **Unknown-face log:** metadata-only (no image/crop/embedding/candidate identity), cooldown dedupe, retention purge.
- **Camera providers:** webcam/ESP32/RTSP/mock validation/probe primitives; real hardware verification external.

## Files created, modified, or removed
Not fully enumerated here (no git history in this workspace). Major areas evidenced by code/docs:
- `ml_engine/` detection/alignment/embeddings/recognition/quality/anti_spoofing/camera/pipeline
- `backend/app/services/ml_runtime.py`, `anti_spoofing.py`, `calibration.py`, `attendance_eligibility.py`, `unknown_face_service.py`, `camera_service.py`
- `backend/app/api/recognition_routes.py`, `camera_routes.py`, related routes/services
- `docs/PHASE3_AUDIT.md`, `docs/SECURITY_AUDIT_PHASE3.md`, `docs/ml-pipeline.md`, `docs/CALIBRATION.md`, `docs/HARDWARE.md`, `docs/PRIVACY.md`

## Algorithms, models, libraries, and technologies used
- OpenCV Zoo YuNet (`face_detection_yunet_2023mar.onnx`) for detection/landmarks.
- OpenCV Zoo SFace (`face_recognition_sface_2021dec.onnx`) for 128-D embeddings.
- ONNX Runtime CPU for PAD model loading/inference plumbing.
- Cosine similarity matching with threshold + ambiguity margin.
- FastAPI/SQLAlchemy/SQLite, React/Vite/TypeScript.
- Pytest for backend/ML tests.

## API and frontend/backend integration
- Recognition status/recognize endpoints expose model/PAD/calibration state and fail-closed reasons.
- Enrollment/recognition/video processing block when model unavailable.
- Frontend shows model/PAD/calibration banners and recognition states (evidence in code/docs).
- Camera probe/provider endpoints exposed.

## Testing methodology and actual test results
Evidence (Phase 3/4 status docs):
- `PROJECT_STATUS.md` / `docs/PHASE4_READINESS.md` report: **115 backend tests passed (2 skipped)**, **54 ML tests passed (1 skipped)**, frontend `typecheck`, `lint` (0 problems), production `build` succeed, `compileall` passes (environment reported in those docs).
- `docs/TESTING.md` lists Phase 3 additions: anti-spoofing/calibration/eligibility/recognition-status tests; ML tests for detector/aligner/embedder/matcher/PAD policy/provider validation.

Caveats (documented): Windows `.bat` and browser UI not executed in that environment; real ESP32/CAM/CCTV hardware unavailable; no consented PAD/recognition evaluation dataset.

## Bugs, issues, and barriers encountered
- Supplied PAD artifact initially lacked verified provenance/preprocess/class mapping (critical).
- No recognition calibration artifact for deployment.
- Camera hardware unavailable for real verification.
- Deprecation warnings (`on_event`, `datetime.utcnow`, Pydantic config) noted.

## Fixes and resolutions
- Fail-closed PAD/calibration/attendance gates implemented.
- Unknown-face logging made metadata-only.
- Camera source validation/SSRF controls and upload/header/body-size hardening (see security audit).
- Genuine pipeline integration replaced fallback path.

## Security, privacy, and safety considerations
- No automatic attendance when PAD/calibration/identity gates are not satisfied.
- PAD unvalidated cannot return LIVE.
- Unknown-face log stores metadata only; retention/purge controls documented.
- Upload validation, request size limits, security headers, auth/RBAC/rate-limit controls (see `SECURITY_AUDIT_PHASE3.md`).

## Known limitations and unresolved dependencies
- PAD provenance/preprocessing/mapping were later resolved in Phase 4, but evaluation/approval remain blocked.
- No calibration artifact installed for this deployment.
- No real camera hardware verification.
- No measured FAR/FRR/APCER/BPCER/ACER claims.

## Final verified outcome
A genuine local face pipeline with fail-closed attendance controls was implemented and covered by automated tests/builds (per reported evidence). Production-grade PAD validation and automatic attendance approval were not achieved.

## Phase completion status
**Implemented / partially verified with explicit blocked items** (see Phase 3 audit labels).

## Next-phase dependencies and recommendations
- Phase 4: recover PAD provenance/preprocessing/class mapping; prove parity; keep fail-closed until evaluation/approval.
- Phase 4A: harden evaluation tooling for real-data readiness (no fake data).
- Future: real calibration artifact, real consented evaluation, hardware verification.
