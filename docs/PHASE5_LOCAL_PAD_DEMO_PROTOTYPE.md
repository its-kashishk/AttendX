# Phase 5 - Local PAD + Face Demo Prototype (Advisory, Unvalidated)

## Status
- **Implementation status:** Implemented for local mentor demo (this workspace state).
- **Verification status:** Automated backend/ML tests and frontend build passed in-session (see results below). Real browser camera/hardware usability depends on local machine permissions/hardware.
- **Production status:** **NOT production-approved.** PAD remains unvalidated; automatic attendance remains disabled.

## Objective and scope
Deliver a working local prototype demonstrating: real camera frame -> YuNet detection -> 5-landmark/112x112 alignment -> real FaceNox PAD ONNX inference (advisory) -> SFace embedding -> cosine matching/unknown/ambiguous rejection -> final decision and attendance-preview UI. Scope included safe backend/frontend integration, tests, and docs, while preserving all Phase 4A PAD safety restrictions.

## Requirements and expected outcomes
- Use real model inference (no fake PAD scores/decisions).
- Show PAD scores clearly as `PAD_SCORE_UNVALIDATED` (advisory only).
- Never convert advisory PAD scores into `LIVE`/validated attendance eligibility.
- Keep `PAD_VALIDATED` unset; keep manifest `evaluation.accepted=false`, `deployment.approved=false`; no production validation artifact.
- Demo attendance preview must be isolated and in-memory only; never write real attendance DB.
- Keep existing production recognition/manual attendance/faculty-approved CCTV behavior and auto-attendance restrictions unchanged.
- Add regression tests/docs/run instructions.

## Initial project state
Before this phase:
- Real pipeline and PAD artifact were present; PAD preprocess/class mapping verified; PAD evaluation/approval unvalidated.
- `/api/recognition/recognize` existed but was fail-closed for auto-attendance.
- PAD adapter returned `PAD_MODEL_UNVALIDATED` before inference when evaluation not accepted (blocking demonstrable advisory scores).
- LiveRecognition UI was basic; LiveAttendance wrote real manual attendance records (not isolated demo preview).
- No dedicated in-memory demo preview endpoint/store.

## Implementation and architectural decisions
### Backend
- **`backend/app/services/anti_spoofing.py`**: allow real ONNX inference when artifact integrity + preprocessing + class mapping are verified; return model-derived `bona_fide_score`/`spoof_score`/raw output with `status=PAD_SCORE_UNVALIDATED`, `validated=false`, `evaluation_accepted=false`, `deployment_approved=false`, advisory message. Missing/mismatch/unverified/inference errors remain fail-closed.
- **`ml_engine/anti_spoofing/liveness.py`**: unchanged fail-closed policy (unvalidated scores do not produce LIVE). `runtime_threshold_binding` remains UNVERIFIED by design.
- **`backend/app/services/demo_preview.py`** (new): process-local in-memory deque store (`maxlen=200`), reset/list/summary; no DB writes/persistence.
- **`backend/app/api/recognition_routes.py`**:
  - added `POST /api/recognition/demo-preview` (staff-auth): runs real pipeline via `require_genuine_model()` + gallery; returns structured PAD advisory + identity/match/candidates + quality/face/decision payload; stores in-memory preview row only.
  - added `GET /api/recognition/demo-preview` and `POST /api/recognition/demo-preview/reset`.
  - decision always includes `PAD_VALIDATION_GATE_BLOCKED` and sets `preview_eligible=false`, `would_write_real_attendance=false` while PAD unvalidated.
  - `/api/recognition/recognize` production flow preserved (no auto-attendance enablement).
  - `/api/recognition/status` includes demo-preview metadata (in-memory, PAD unvalidated).

### Frontend
- **`frontend/src/pages/LiveRecognition.tsx`**: replaced with dark/glassmorphism local demo UI (live camera start/stop/device select, scan/auto-scan, bbox+5-landmark overlay, PAD advisory panel, identity panel, decision states, in-memory preview log/reset, explicit safety banners).
- **`frontend/src/services/api.ts`**: added demo-preview API methods.
- **`frontend/src/components/ModelBanner.tsx`**: corrected messaging (advisory scores possible when preprocess/class-map verified; still unvalidated/no LIVE/no auto-attendance).
- **`frontend/src/components/Sidebar.tsx`**: label changed to "Live PAD Demo".
- **`frontend/src/pages/LiveAttendance.tsx`**: clarified real attendance/manual DB flow is separate from demo preview.

## Files created, modified, or removed
### Created
- `backend/app/services/demo_preview.py`
- `backend/tests/test_demo_preview.py`
- `docs/PAD_DEMO_PROTOTYPE.md`
- `docs/PHASE5_LOCAL_PAD_DEMO_PROTOTYPE.md` (this document)

### Modified
- `backend/app/services/anti_spoofing.py`
- `backend/app/api/recognition_routes.py`
- `backend/tests/test_anti_spoofing.py`
- `frontend/src/pages/LiveRecognition.tsx`
- `frontend/src/pages/LiveAttendance.tsx`
- `frontend/src/components/ModelBanner.tsx`
- `frontend/src/components/Sidebar.tsx`
- `frontend/src/services/api.ts`

### Not modified (safety-critical)
- `ml_engine/checkpoints/pad_model.onnx` (original artifact unchanged)
- `ml_engine/checkpoints/pad_model.onnx.json` approval/evaluation flags unchanged (`false`/`false`)
- no `backend/calibration/pad_validation.json` created
- no `backend/attendance.db` schema/data changes
- no PAD_VALIDATED enablement

## Algorithms, models, libraries, and technologies used
- YuNet face detection (OpenCV Zoo ONNX)
- 5-point similarity alignment to 112x112
- FaceNox PAD ONNX Runtime inference (real model output; advisory/unvalidated)
- SFace 128-D embedding + cosine similarity matcher
- FastAPI / SQLAlchemy / SQLite (existing), React + TypeScript + Vite + Tailwind

## API and frontend/backend integration
- Frontend `Live PAD Demo` calls `POST /api/recognition/demo-preview` with captured frame.
- Response drives overlay, PAD panel, identity panel, decision state, and preview log.
- Preview log uses in-memory backend endpoints; no attendance DB endpoints used by demo preview.
- Existing manual attendance page still uses real attendance API (separately labeled).

## Testing methodology and actual test results
Executed in this session (actual):

| Command | Result |
|---|---|
| `venv\Scripts\python.exe -m pytest backend/tests/test_anti_spoofing.py backend/tests/test_recognition_status.py backend/tests/test_demo_preview.py ml_engine/tests/test_genuine_pipeline.py -q` | **25 passed, 15 warnings in 4.96s** |
| `venv\Scripts\python.exe -m pytest backend/tests ml_engine/tests -q` | **197 passed, 3 skipped, 616 warnings in 46.05s** |
| `venv\Scripts\python.exe -m compileall -q ml_engine backend scripts` | **exit code 0** |
| `frontend: npm run -s build` | **PASS** (`✓ built`, 9.47s; existing chunk-size warning only) |

Notes:
- Warnings are existing deprecation/test-environment warnings (FastAPI `on_event`, Pydantic class config, httpx TestClient deprecation, some `datetime.utcnow()` in tests); no failures.
- Real browser camera interaction was not automated.

## Bugs, issues, and barriers encountered
- PowerShell here-string quoting initially caused malformed file writes for new files; files were recreated and normalized to UTF-8 (no BOM) before tests.
- Existing unrelated frontend chunk-size warning remains (non-blocking build).
- Runtime threshold binding remains UNVERIFIED (known design limitation; demo uses advisory reference only).

## Fixes and resolutions
- Recreated affected files and re-ran targeted/full tests and frontend build successfully.
- Preserved fail-closed semantics by forcing demo decision to blocked with `PAD_VALIDATION_GATE_BLOCKED`.

## Security, privacy, and safety considerations
- Advisory PAD scores are real model outputs but explicitly unvalidated.
- No conversion to LIVE/validated attendance.
- No demo DB writes; in-memory only.
- Existing production gates unchanged.
- No secrets/biometric raw images stored by demo preview store (stores decision metadata only).

## Known limitations and unresolved dependencies
- PAD evaluation/approval/calibration/validation artifact still missing (deployment blocked).
- Real camera availability/permissions are environment-dependent.
- Demo preview is process-local and cleared on restart.
- No measured production accuracy/security claim.

## Final verified outcome
A locally runnable demo prototype was implemented: real detection/alignment/PAD inference/embedding/matching/decision with a professional demo UI and isolated in-memory preview log. Automated tests and frontend build passed. Safety gates remained fail-closed.

## Phase completion status
**Completed for local demo prototype scope; NOT approved for production attendance.**

## Next-phase dependencies and recommendations
- Real consented identity-disjoint PAD dataset collection protocol (authorized) and evaluation run.
- Calibration artifact for deployment threshold.
- Signed/approved PAD validation artifact and explicit runtime threshold-binding design + tests.
- Hardware/browser acceptance on target demo machine.
