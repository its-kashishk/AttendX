# Phase 2 Implementation Report

Scope: backend, database, security and core-logic repair. No face-model or anti-spoofing work was done (Phase 3/4).

## Summary by audit finding

Test evidence refers to files in `backend/tests/` (all 56 passed; see PHASE_2_TEST_REPORT.md).

| ID | Original issue | Files changed (main) | What changed | Tests | Result | Remaining limitation |
|---|---|---|---|---|---|---|
| C1 | No real recognition model; random-projection "embedding" | `services/ml_runtime.py`, `api/student_routes.py`, `api/recognition_routes.py`, `api/cctv_routes.py`, `frontend/.../ModelBanner.tsx` | **Not fixed (Phase 3).** Made honest: when only the fallback embedder exists, enrollment/recognition/video processing return 503 `model_unavailable`; UI banner shows the state | `test_model_unavailable_blocks_enrollment_and_recognition` | pass | Real SCRFD/ArcFace not integrated |
| C2 | Heuristic "anti-spoofing" | — | **Not addressed (Phase 4).** Gate now requires liveness == LIVE | covered by C3 gate code | — | MiniFASNet not integrated |
| C3 | INCONCLUSIVE liveness still created attendance | `api/recognition_routes.py`, `api/cctv_routes.py` | Attendance requires quality ACCEPTED + liveness LIVE + recognised; CCTV video path treats non-LIVE as unverified (→ INCONCLUSIVE) | gate code reviewed; **end-to-end not testable without a model** | INV | verify in Phase 3/5 |
| C4 | `.env` never loaded; hardcoded JWT secret | `core/config.py`, `auth/security.py`, `main.py`, `cli.py`, `.env.example`, `.gitignore` | Central validated settings; startup refusal on missing/short/known-default secret; `init-env` | `test_known_default_secret_refused`, `test_missing_and_short_secret_refused`, `test_env_file_is_loaded`; live check: server exits with `ConfigError` | pass | — |
| C5 | Tests dropped tables of the real DB | `tests/conftest.py` (old `test_api.py`, `test_comprehensive.py` removed) | Per-test temporary DB built from real migrations; guard asserts the app DB path is never used | `test_tests_never_use_application_database` | pass | — |
| C6 | No ownership checks; students could create courses/export | `services/scope.py`, every router | Role + ownership checks on all endpoints (404 out of scope, 403 by role, 401 unauthenticated) | `test_authorization.py` (12 tests) | pass | — |
| C7 | Session state machine unenforced | `services/session_service.py`, `api/session_routes.py` | scheduled→active→completed, cancel from scheduled/active with reason; atomic conditional UPDATE; validation of course, section, assignment, time order; attendance only in active sessions (CCTV approval also in completed) | `test_sessions.py` (7 tests) | pass | — |
| C8 | Wrong percentage denominator | `services/attendance_service.py` | Single `compute_percentages`: only completed sessions of the student's own section (optional course/date); `None` when no eligible sessions; used by dashboard, lists, profile, reports | `test_attendance_percentage.py` (3 tests) | pass | Uses current section only |
| C9 | CCTV outcomes/policy/section scoping | `services/checkpoint_service.py`, `api/cctv_routes.py`, models | 4 validated outcomes; configurable offsets/window/min positives per session; policy: all valid → ≥min = PRESENT else REVIEW_REQUIRED; fewer valid → PARTIAL_EVIDENCE; suggestions only for the session's section; synthetic simulate endpoint removed; video offsets use video time, missing footage → CAMERA_UNAVAILABLE | `test_cctv.py` (8 tests) | pass for API path | Video-processing path (needs a model) untested |
| C10 | Approval inconsistent; "Request review" rejected | `checkpoint_service.review`, `Approvals.tsx` | approve/reject/needs_manual_check with reasons; approve of non-PRESENT needs explicit final status + reason; only approval writes a record (source `cctv`, approver, time, policy); reviewed suggestions are frozen on re-aggregation | `test_approval_is_only_path…`, `test_reject_and_manual_review…` | pass | — |
| C11 | Invalid outcomes / wrong-session checkpoints accepted | `checkpoint_service.record_observation` | Enum validation, session–checkpoint match, section membership, dedupe | `test_outcomes_validated_and_deduplicated`, `test_checkpoint_session_mismatch…` | pass | — |
| C12 | SQLite FKs not enforced | `database/database.py`, `cli.py` | `PRAGMA foreign_keys=ON` on every connection (also re-enabled after migrations) | `test_foreign_keys_enforced_on_connections`; `cli check` | pass | — |
| C13 | Anyone could set threshold 0.0; 3 pipeline instances | `services/settings_service.py`, `api/settings_routes.py`, `api/recognition_routes.py`, `services/ml_runtime.py` | Admin-only, bounded 0.30–0.95, persisted, audited; one shared pipeline | `test_threshold_and_settings_admin_only` | pass | Calibration itself is Phase 3/4 |
| C14 | Mixed model versions / inactive students in gallery | `ml_engine/pipeline.py` (`load_gallery`) | Only active students and templates of the loaded model version | code review (needs model for e2e) | INV | — |
| C15 | Uploaded videos retained under client filename | `api/cctv_routes.py` | Random filename, extension allow-list, size limit, deleted in `finally` | — (path needs model to run end-to-end) | INV | — |
| C16 | Prefilled/demo credentials; reseeding | `Login.tsx`, `scripts/seed_demo.py`, `start.bat` removed, new `.bat` files, `cli.py` | No prefill/credentials; demo data is opt-in (`--confirm`, empty DB only, random password); no seeding at startup; `check` warns about old demo passwords | `grep` of frontend finds no demo credentials; live probe | pass | Windows scripts not run on Windows |
| C17 | Reports ignore filters, IDs only, PDF truncation | `api/report_routes.py`, `services/report_service.py` | CSV/Excel/PDF with names, course/section, metadata, real filters, all rows (limit 100 000 → 413), scoped | `test_reports_and_models.py` (6 tests) | pass | — |
| C18 | Logout/password/rate limit/bcrypt | `auth/*`, `services/rate_limit.py`, `api/auth_routes.py`, `api/user_routes.py` | See SECURITY_NOTES.md | `test_security_config.py` (12 tests) | pass | Rate limiter in-memory |
| C19 | No Alembic | `backend/migrations/*`, `cli.py` | Baseline + `0002_phase2`, backup/restore wrapper, drift test | `test_database.py` (8 tests) | pass | Tested on a synthetic legacy DB, not your real file |
| C20 | Aggregate returned `{}`; mixed timezones | `api/cctv_routes.py`, `services/timeutil.py`, models | Explicit serialisation; all stored times naive UTC; "today"/day filters use `APP_TIMEZONE` (default Asia/Kolkata, `tzdata` added) | `test_daily_and_monthly_reports` | pass | — |

## Other changes
- Faculty–course–section model: `faculty_assignments`, real `Section` rows (students/sessions link by `section_id`).
- Admin UI (Administration page) for users, courses, sections and assignments — without it faculty could not create sessions.
- Student role: own-attendance page; role-aware navigation; 401 handling and real logout in the frontend.
- `vite` dev server and backend bind to 127.0.0.1 only; `--reload` removed from the launcher.
- Biometric deletion endpoint (explicit, audited). Retention design in SECURITY_NOTES.md.
- `scikit-learn` added to requirements (needed by the evaluation script, Phase 4).

## Files
Added/changed counts: see `git diff --stat` in the repository; major new files: `backend/app/core/config.py`, `cli.py`, `services/scope.py`, `migrations/versions/0002_*`, `tests/*`, `*.bat`, six documents.

## Not done in Phase 2 (by design)
Face detection/alignment/embedding/liveness replacement; unknown-face logging; evaluation; ESP32 adapter; entry/exit tracking; automated retention job; frontend redesign (Phase 8); frontend automated tests.
