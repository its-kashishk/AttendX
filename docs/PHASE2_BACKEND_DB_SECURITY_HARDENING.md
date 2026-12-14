# Phase 2 - Backend, Database, and Security Hardening

## Status
- **Implementation status:** Implemented (per repository report).
- **Verification status:** Automated tests reported as passing in Phase 2 test report; no browser/real-hardware/Windows-script verification.
- **Safety impact:** Preserved fail-closed biometric behavior; no PAD validation/approval granted.

## Objective and scope
Phase 2 focused on backend, database, security, and core-logic repair after the Phase 1 audit. Explicitly out of scope (per report): real face-model integration and real anti-spoofing/PAD model validation (Phase 3/4).

## Requirements and expected outcomes
Evidence from `PHASE_2_IMPLEMENTATION_REPORT.md` maps Phase 1 audit findings C1-C20 to expected remediations, including:
- safe config/secret handling
- test isolation from real DB
- RBAC/ownership enforcement
- session state machine and attendance rules
- correct attendance percentage denominator
- CCTV outcome/policy/approval integrity
- SQLite FK enforcement and Alembic migrations
- settings/threshold controls and auditability
- report correctness and biometric deletion controls

## Initial project state
Phase 1 audit identified critical correctness/security gaps (see [PHASE1_AUDIT_BASELINE.md](PHASE1_AUDIT_BASELINE.md)). The codebase had unsafe defaults/behaviors requiring hardening.

## Implementation and architectural decisions
(From `PHASE_2_IMPLEMENTATION_REPORT.md` - evidence-based summary)
- Centralized validated settings; startup refusal on missing/short/known-default `SECRET_KEY`; `.env` loading; CLI env/init support.
- Per-test temporary DB built from real migrations; guard preventing tests from using `backend/attendance.db`.
- Role + ownership checks across endpoints via scope/service logic (401/403/404 as appropriate).
- Session lifecycle enforced (`scheduled -> active -> completed/cancelled`) with atomic conditional transitions and validation.
- Attendance percentage unified to a single computation over eligible completed sessions (section/course/date aware); returns `null` when no eligible sessions.
- CCTV: validated outcomes, checkpoint/session/section consistency, policy-based suggestion aggregation, no synthetic simulate endpoint in production path; approval-only final attendance write; reviewed suggestions frozen.
- SQLite foreign keys enforced on every connection.
- Admin-only bounded threshold/settings persisted and audited; shared ML pipeline runtime.
- Reports fixed (filters/names/metadata/all rows/format exports) with scoped access.
- Auth/session hardening: logout revocation, password-change invalidation, rate limiting, bcrypt/password policy handling (see SECURITY_NOTES).
- Alembic baseline + Phase 2 migration with backup/restore wrapper; drift/idempotency handling.
- Added faculty-course-section assignment model (`faculty_assignments`, real `Section` rows).

## Files created, modified, or removed
Detailed file-level inventory is **not fully enumerated** in a single machine-readable manifest in the repo; the Phase 2 report states "see `git diff --stat` in the repository" and lists major new files:
- `backend/app/core/config.py`
- `backend/app/cli.py`
- `backend/app/services/scope.py`
- `backend/migrations/versions/0002_*` (Phase 2 migration)
- `backend/tests/*` (new/rewritten tests)
- Windows `.bat` scripts
- Phase 2/root documentation files

Also removed/replaced: old unsafe test files (`test_api.py`, `test_comprehensive.py`) and removed `start.bat`/demo-prefill behavior (per report).

## Algorithms, models, libraries, and technologies used
- FastAPI, SQLAlchemy, SQLite, Alembic
- JWT/bcrypt/rate limiting
- Pydantic/config validation
- Pytest
- OpenCV/ONNX/ML pipeline components existed, but real model/PAD work deferred.

## API and frontend/backend integration
- Backend routes hardened with authz/scope checks.
- Frontend adjusted for honest model-unavailable state, role-aware navigation, logout/401 handling, admin UI for users/courses/sections/assignments, no demo credential prefill.
- Frontend behavior was type-checked/built but not browser-tested (per test report).

## Testing methodology and actual test results
Source: `PHASE_2_TEST_REPORT.md` (actual run reported in that environment).

| Command | Reported result |
|---|---|
| `cd backend && python -m pytest tests -v` | **56 passed** (~12 s) |
| `PYTHONPATH=.:backend python -m pytest ml_engine/tests -v` | **4 passed** (synthetic images; no real face model) |
| `cd frontend && npx tsc --noEmit` | exit 0 |
| `cd frontend && npm run build` | succeeded (chunk-size warning) |
| CLI/migration smoke (`init-env/migrate/create-admin/check`) | reported OK; second migrate no-op |
| Live server probe (17 scenarios) | reported safe outcomes for all 17 |
| Startup with old default SECRET_KEY | refused (`ConfigError`) |
| Startup on legacy un-migrated DB | refused with schema mismatch |

Phase 1 defect probe table in `PHASE_2_TEST_REPORT.md` shows before/after outcomes for P1-P17.

**Not verified:** Windows `.bat` scripts, real browser behavior, webcam/real model flows, migration of the real user database.

## Bugs, issues, and barriers encountered
- Real face model/PAD not integrated (deferred).
- Some paths require real models/hardware/browser for end-to-end verification.
- Migration verified on synthetic legacy DB, not the actual production/user DB.

## Fixes and resolutions
C1-C20 mapped in `PHASE_2_IMPLEMENTATION_REPORT.md` with status/tests/remaining limitations. Key safety fix: biometric features fail closed when only fallback/unavailable model state exists (model-unavailable 503 behavior).

## Security, privacy, and safety considerations
- Secret handling hardened; no default secret allowed.
- RBAC/ownership enforced.
- Foreign keys enforced; migrations with backup/restore.
- Biometric deletion endpoint added (explicit/audited).
- No real PAD validation/automatic biometric attendance enablement.

## Known limitations and unresolved dependencies
- C1 real recognition model not integrated (Phase 3).
- C2 anti-spoofing not addressed except gate behavior (Phase 4).
- End-to-end liveness/recognition/video paths need real models.
- Windows scripts and frontend browser behavior unverified.

## Final verified outcome
Phase 2 backend/DB/security hardening was reported implemented with 56 backend + 4 ML (synthetic) automated tests passing in the recorded environment. Hardware/browser/real-model flows remained unverified.

## Phase completion status
**Completed for scoped Phase 2 hardening (per report), with documented unverified/out-of-scope areas.**

## Next-phase dependencies and recommendations
- Phase 3: integrate genuine detection/alignment/embedding/matching and real model handling.
- Phase 4: PAD provenance/preprocessing/evaluation/validation gate (no fake validation).
- Phase 5+: UI/hardware/real evaluation only with evidence.
