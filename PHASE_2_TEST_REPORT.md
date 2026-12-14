# Phase 2 Test Report

All results below were produced by actually running the commands in this environment (Linux sandbox, Python 3.12.3, Node 22). **No test was run on Windows** and **no test was run in a real browser.**

## Environment safety
Tests set `DATABASE_URL` to a temporary file before the app is imported, give every test its own fresh database built with the real Alembic migrations, enable SQLite foreign keys, and abort if the configured database is `backend/attendance.db`. After the full run, `backend/` contained no `attendance.db`.

## Commands and results

| Command | Result |
|---|---|
| `cd backend && python -m pytest tests -v` | **56 passed** in ~12 s |
| `PYTHONPATH=.:backend python -m pytest ml_engine/tests -v` | **4 passed** (synthetic images only; they do not exercise a real face model) |
| `cd frontend && npx tsc --noEmit` | exit 0, no errors |
| `cd frontend && npm run build` | succeeded (one >500 kB chunk warning) |
| `python -m app.cli init-env / migrate / migrate / create-admin / check` on an empty directory | all OK; second `migrate` reported "nothing to do" and made no backup |
| Live server probe (uvicorn on 127.0.0.1, 17 scenarios from the Phase 1 audit) | all 17 now return the safe result (see below) |
| Start backend with the old default `SECRET_KEY` | refuses with `ConfigError` |
| Start backend on a legacy (un-migrated) database | refuses: "Database schema is 'legacy', expected '0002_phase2'" |

### Phase 1 defect probe, before → after (live server)

| Probe | Phase 1 | Now |
|---|---|---|
| P1 student creates course | 200 | 403 |
| P2 student lists all students | 200 (all) | only own record |
| P3 student downloads attendance export | 200 | 403 |
| P4 other faculty starts someone's session | 200 | 403 |
| P5 section-B student marked in section-A session | 200 | 409 |
| P6 completed session restarted | 200 | 409 |
| P7 attendance into never-started session | 200 | 409 |
| P8 end before start | 200 | 422 |
| P9 non-existent course | 200 | 422 |
| P10 % for student with no eligible sessions | 25.0 | `null` (0 eligible) |
| P11 suggestions for students outside the section | created | only section members |
| P12 other faculty approves a suggestion | silently accepted | 403 |
| P13 re-aggregation after approval | rewrote approved suggestion | approved suggestion frozen (test) |
| P14 invented outcome `BANANA` | 200 | 422 |
| P15 checkpoint from another session | 200 | 404 |
| P16 `PRAGMA foreign_keys` | 0 | 1 (test + `cli check`) |
| P17 faculty sets threshold 0.0 | 200 | 403 (admin only; 0.0 → 422) |

## Automated tests (56) by file

| File | Tests | Covers |
|---|---|---|
| `test_security_config.py` | 12 | secret refusal, `.env` loading, test-DB isolation, password policy/72-byte rule, 401s, no hashes in responses, logout revocation, password change invalidation, deactivated-user token, login rate limit, audit contains no secrets |
| `test_authorization.py` | 12 | student cannot create course/session/student/attendance or export; student sees only self; faculty sees only assigned sections; cannot create for unassigned section; faculty A vs B on sessions, attendance and CCTV review; export scope; admin-only threshold/settings; admin user & assignment management; admin student CRUD, duplicate ID, section move, search, deactivate |
| `test_database.py` | 8 | FK enforcement; duplicate attendance; unique checkpoint sequence; models == migrated schema; legacy-data migration preserves rows/hashes/embeddings and maps sections, assignments, sources, statuses; idempotency; refusal on conflicting data; automatic restore after failed migration |
| `test_sessions.py` | 7 | valid lifecycle; every invalid transition; cancel with reason; attendance only in active sessions; other-section student; creation validation; correction ownership/reason/audit |
| `test_attendance_percentage.py` | 3 | section/course denominators, cancelled/active excluded, zero eligible = null, dashboard consistency |
| `test_cctv.py` | 8 | four checkpoints with windows; outcome validation and dedupe; session/checkpoint mismatch; policy outcomes (PRESENT / REVIEW_REQUIRED / PARTIAL_EVIDENCE); camera-unavailable not absence; approval is the only way to a final record and is frozen afterwards; reject/manual-check need reasons; simulate endpoint gone |
| `test_reports_and_models.py` | 6 | CSV names/metadata/all rows (75 > old 40-row PDF cap); filters; XLSX and PDF contain every row; daily & monthly; 503 `model_unavailable`; explicit biometric deletion |

## NOT verified (needs hardware, models, Windows or a browser)

| Item | Why |
|---|---|
| Webcam capture, camera permission handling, camera selection | needs a browser and camera |
| Enrollment, recognition, liveness gate end-to-end, CCTV video processing | needs a genuine model (Phase 3/4) |
| `setup.bat`, `start_*.bat`, `backup_database.bat` | not run on Windows |
| Frontend behaviour of all pages | compiled and type-checked only; no browser or component tests |
| Migration of **your** existing database | the upload contained no database; verified on a synthetic database built from the original schema |
| CORS in a real browser | configured, not exercised |
