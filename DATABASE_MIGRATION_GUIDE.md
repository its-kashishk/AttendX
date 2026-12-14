# Database Migration Guide

## Where your data is

`backend\attendance.db` (SQLite). Earlier versions also used this file when started from the `backend` folder (which `start.bat` did). If you started uvicorn from another folder, look for `attendance.db` there and copy it to `backend\` before upgrading.

Schema is now managed by **Alembic** (`backend/migrations`). `Base.metadata.create_all()` is no longer used by the application.

| Revision | Contents |
|---|---|
| `0001_baseline` | The exact schema the original project created (captured from its models). |
| `0002_phase2` | Phase 2 changes (below). |
| `0003_unknown_faces` | Additive: creates the `unknown_face_events` table and its indexes. No existing table or row is modified. |

## Upgrading (one command)

```powershell
cd backend
.\venv\Scripts\Activate.ps1
python -m app.cli migrate
```

What happens:
1. If the schema is already current, nothing is done.
2. Otherwise a consistent copy is written to `backend\backups\attendance-pre-migration-<timestamp>.db` using SQLite's backup API and integrity-checked.
3. A database created by the original project (tables present, no `alembic_version` table) is *stamped* as `0001_baseline` — no table is touched — then upgraded.
4. If anything fails, the backup is copied back automatically and the error is shown. SQLite cannot roll back schema changes by itself, which is why this backup/restore step exists.

## What 0002 changes (data-preserving)

| Area | Change | Existing data |
|---|---|---|
| users | `student_id`, `token_version`, `password_changed_at`, `last_login_at` | kept; hashes untouched |
| revoked_tokens | new table (logout) | — |
| sections | `branch`/`semester` NOT NULL default `''`; unique (branch, semester, name) | trimmed |
| students | `section_id` → sections | a Section row is created for every distinct (branch, semester, section) and linked |
| class_sessions | `section_id`, `started_at`, `ended_at`, `cancel_reason`, checkpoint config, `policy_version`; indexes | section matched by name + course branch/semester, else unique name, else a new Section is created; `started_at`/`ended_at` copied from the old times |
| faculty_assignments | new table | one row per (faculty, course, section) found in existing sessions, so faculty keep access to their history |
| checkpoints | `window_start`, `window_end`, `status_reason`; unique (session, sequence) | windows computed; `technical_failure` → `camera_unavailable` |
| checkpoint_observations | `status_reason`, `model_version`, `recorded_by`, `observed_at` | `observed_at` = `created_at` |
| attendance_suggestions | counts, `required_checkpoints`, `policy_version`, `review_reason`, `final_status`, `updated_at`; unique (session, student) | `pending/approved/rejected` → `PENDING_REVIEW/APPROVED/REJECTED`; policy `legacy-v1.0` |
| attendance_records | `source`, `recorded_by`, `approved_by`, `approved_at`, `suggestion_id`, `policy_version`, `model_version` | `marked_by` auto/manual/cctv_approved → source webcam/manual/cctv; CCTV records linked to their approved suggestion |
| audit_logs | indexes on action and timestamp | kept |
| app_settings | new table | — |

The migration **stops before changing anything** if existing data violates a rule it introduces (duplicate checkpoint sequence, two suggestions for one student and session, duplicate sections), listing the offending rows.

Face templates created by the old fallback embedder are kept but are **not used**: the gallery only loads templates whose `model_version` matches the loaded model. Re-enroll students after upgrading. `/api/recognition/status` reports how many templates are incompatible.

## What 0003 changes (additive)

`0003_unknown_faces` creates `unknown_face_events` (metadata-only review log for faces that did not match). It adds no column to any existing table and deletes no rows, so it is safe to run on a live database; the automatic pre-migration backup is still taken and remains the recommended rollback.

## Foreign-key violations

Old databases never enforced foreign keys. If the upgrade reports rows referencing missing records, nothing is kept changed (the backup is restored). Inspect the listed tables, fix or remove the orphan rows deliberately, and migrate again. Only if you understand the consequences: `set ALLOW_FK_VIOLATIONS=1` before migrating.

## Restoring a backup manually

1. Stop the backend.
2. Copy the current `backend\attendance.db` somewhere safe.
3. Copy the chosen file from `backend\backups\` to `backend\attendance.db`.
4. Run `python -m app.cli migrate` (a restored pre-migration copy will be upgraded again) and `python -m app.cli check`.

## Creating future migrations

```powershell
cd backend
alembic revision --autogenerate -m "describe change"
```
Review the generated file (SQLite uses batch mode), add data-conversion steps, and add a test. `tests/test_database.py::test_models_match_migrated_schema` fails if models and migrations drift apart.

## Verified

`tests/test_database.py` builds an original-schema database with data, migrates it and checks row counts, password hashes, embedding bytes, section links, assignments, source mapping, suggestion statuses and `PRAGMA foreign_key_check`; it also checks idempotency, the refusal on conflicting data, and automatic restore after a failed migration.
