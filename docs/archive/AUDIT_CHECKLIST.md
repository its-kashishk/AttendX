> **Superseded (Phase 2, Dec 2026).** This file predates the Phase 1 engineering audit and contains verification claims that were found to be unsupported by the code. Kept only for history. See PROJECT_STATUS.md for the current, evidence-based status.

# Phase 1 — Audit Checklist: AI-Based Face Recognition Attendance Management System
**Date:** 2026-10-21 • Environment: Linux sandbox, Python 3.13, Node 18, no GPU

## 1. Security & Configuration
| # | Check | Result | Evidence |
|---|---|---|---|
| S1 | `.env` in distributable ZIP | **FAIL** | `backend/.env` present in ZIP (excluded by `.gitignore` but not ZIP exclusion). Contains `SECRET_KEY=dev-secret-key-change-in-production-min-32-chars-long-please-change` — default dev key exposed in archive. |
| S2 | `.env.example` placeholder only | PASS | Contains placeholder `change-me-...` |
| S3 | `.gitignore` excludes secrets/venvs/db/node_modules | PASS (improved) | Has `.env`, `*.db`, `venv/`, `node_modules/`, `dist/`, `*.onnx` |
| S4 | JWT auth, expiration, bcrypt hashing | PASS | `security.py` uses `bcrypt` 4.0.1 direct, `HS256`, 480min expiry, `OAuth2PasswordBearer` |
| S5 | RBAC admin-only actions | PASS (partial) | `register` requires `admin`; `manual/correct` requires `faculty/admin`; `audit` requires `faculty/admin`. Need verify `student` role cannot access approvals. |
| S6 | Input validation, file upload limits | **FAIL** | No size limit, no allowed file type check in `cctv_routes.upload_video`; no `max_upload_size` middleware |
| S7 | Biometric protection (no embedding exposure/logs) | PASS | `FaceTemplate` never returned via API; only count/status; pipeline never logs embeddings |
| S8 | CORS restricted | PASS | `origins=http://localhost:5173,http://127.0.0.1:5173` not wildcard |
| S9 | No hardcoded production secrets | PASS | No API keys/CCTV creds in source |
| S10 | Nested ZIPs in final archive | **FAIL** | Previous delivery left `attendance-management-system.zip` inside workspace; should not be in final ZIP |

## 2. Backend Dependencies & Tests
| # | Check | Result | Evidence |
|---|---|---|---|
| B1 | `requirements.txt` imports resolvable | PASS | `pip install -r requirements.txt` succeeds (onnxruntime generic, no pin) |
| B2 | No unused/conflicting deps | **WARN** | `passlib` listed but not used (switched to `bcrypt` direct); `alembic` listed but no migrations folder |
| B3 | Module paths `ml_engine` | **WARN** | Duplicate dirs `ml-engine/` (hyphen, no __init__) and `ml_engine/` (authoritative). Backend imports `ml_engine.pipeline` works because parent in `sys.path`, but `ml-engine` is dead code & confusing |
| B4 | Backend tests | **PARTIAL** | 5 tests PASS (login, crud, duplicate, cctv, audit). Coverage missing: invalid inputs, unauthorized, empty datasets, inactive session, expired token, file-type rejection |
| B5 | DB init/migrations | PASS | `Base.metadata.create_all` + `seed_demo.py` works; no Alembic history — acceptable for SQLite MVP |
| B6 | Duplicate attendance prevention | PASS | `UniqueConstraint(student,session)` + pre-check → 409 verified |
| B7 | Session status validation | PASS | `mark_attendance` checks `status in (active,scheduled)` |
| B8 | Timezone handling | WARN | Uses deprecated `datetime.utcnow()` (naive) — should use `datetime.now(timezone.utc)` |
| B9 | Transaction safety | PASS | Commit per operation, rollback on exception (SQLAlchemy default) |

## 3. Frontend Build
| # | Check | Result | Evidence |
|---|---|---|---|
| F1 | `package.json` + lockfile install | PASS | `npm install` 196 packages; `npm run build` succeeds 5.25s, 696KB |
| F2 | TypeScript checks | PASS (after fixes) | Fixed `useEffect async` errors, `ImportMeta.env` typing; no `any` suppressions |
| F3 | API contract match | PASS | Frontend `api.ts` matches backend routes (tested live) |
| F4 | Loading/empty/error/permission states | **PARTIAL** | Most pages have empty states; `LiveRecognition` handles errors; `AuthContext` handles 401 → logout not implemented on 401 refresh |
| F5 | Hardcoded UI data | PASS | No fake dashboard numbers — all from `/api/analytics/*` except one (see Analytics defect) |
| F6 | Form validation | PASS | Enrollment requires 2 images; manual correction requires reason≥3 chars (backend enforced) |

## 4. Face Recognition Pipeline
| # | Check | Result | Evidence |
|---|---|---|---|
| R1 | End-to-end pipeline (detect→align→quality→embed→match→unknown) | PASS | `ml_engine/pipeline.py` implements all; tested with synthetic images |
| R2 | ONNX model exists/loads | **FAIL** | No weights in `ml_engine/weights/`; code falls back to `fallback-cpu-1` deterministic embedding (128-dim random projection). **Not a trained model**; labeled only in `model_version` but UI doesn't warn user it's demo-quality |
| R3 | Fallback clearly marked demo-only | **FAIL** | Frontend shows `Model: fallback-cpu-1` but no warning that accuracy is not production; may be mistaken for real ArcFace |
| R4 | Embedding dims & normalization | PASS | Fallback L2-normalized; cosine similarity = dot; ONNX path also normalizes |
| R5 | Threshold configurable | **PARTIAL** | In-memory per-process (`FacePipeline.threshold`), changed via `/recognition/threshold` but lost on restart; not persisted in DB/env file |
| R6 | Enrollment consistency | PASS | `enrollment/manager.py` quality gates, 3 images min, duplicate handling via delete+reinsert |
| R7 | Multiple faces handling | PASS | `detect_single_largest` picks largest; `detect` returns all |
| R8 | Unknown rejection | PASS | `matcher.match` returns unknown if score<threshold; frontend shows UNKNOWN badge; never auto-assigns |

## 5. Anti-Spoofing / Liveness
| # | Check | Result | Evidence |
|---|---|---|---|
| L1 | Liveness model loaded & used | **FAIL** | No MiniFASNet weight; `LivenessDetector` falls back to heuristic (laplacian/saturation/grad). Heuristic scores `≥0.7` → LIVE, `≤0.4` → SPOOF, 0.4-0.7 → INCONCLUSIVE. Heuristic not validated against prints/replays; false LIVE likely |
| L2 | Spoof blocks attendance | PASS | `process_frame` returns `spoof_suspected` and does NOT mark attendance |
| L3 | Fail-safe when model unavailable | **WARN** | Currently returns `INCONCLUSIVE` not `LIVE`; but attendance allowed when `LIVE` or `INCONCLUSIVE` — no secure-mode enforcement |
| L4 | Demo mode explicit | **FAIL** | UI shows `LIVE/INCONCLUSIVE/SPOOF` badge but no disclaimer that heuristic is demo-only |
| L5 | Limitations documented | PARTIAL | README says “heuristic + MiniFASNet interface” but not quantified |

## 6. CCTV Video Processing
| # | Check | Result | Evidence |
|---|---|---|---|
| C1 | Video validation (format/size/duration) | **FAIL** | `upload_video` only `shutil.copyfileobj` with no check for extension, MIME, size, duration |
| C2 | Decode & sample frames | **FAIL** | Current code `cap = cv2.VideoCapture(path)` then immediately ignores frames; does NOT sample real frames — generates `random` outcomes `PRESENT_OBSERVED/NOT_OBSERVED` with `seed(hash(...))` — **simulated, not real detections** |
| C3 | Real recognition pipeline | **FAIL** | Gallery loaded but never used for actual face detection; observations are random |
| C4 | Checkpoint association | PASS | Creates 4 checkpoints at 0,10,20,30 min via `schedule_checkpoints` |
| C5 | Deduplication | PASS | Unique constraint `(session,student,checkpoint)` prevents duplicates |
| C6 | Uncertainty routing | PASS | `aggregate_suggestions` maps 2-4 → PRESENT, 0-1 → REVIEW_REQUIRED, partial <4 → REVIEW |
| C7 | Approval required | PASS | `approve_suggestion` only path to final `AttendanceRecord`; frontend approval queue exists |
| C8 | Only demo mode may use random | **FAIL** | Random is default, not gated by explicit demo flag; user sees “video processed (demo mode)” but label not prominent enough and no real mode available |
| C9 | Status/errors stored | PARTIAL | `Checkpoint.status` pending/completed/technical_failure exists but never set to completed after processing |
| C10 | Resource limits | FAIL | No ffmpeg dependency check, no max video length, no cleanup of `temp_videos/` |

## 7. Analytics & Reports
| # | Check | Result | Evidence |
|---|---|---|---|
| A1 | Hardcoded average percentage | **FAIL** | `analytics_routes.overview` returns `"attendance_percentage_avg": 78.5` fixed — not computed |
| A2 | Pending approvals vs records | PASS | Correctly queries `AttendanceSuggestion pending` |
| A3 | Totals/percentages from DB | **PARTIAL** | `calculate_percentage` correct (present/total_sessions); but `total_sessions` counts all sessions if none completed — denominator documented but may mislead |
| A4 | Empty datasets & division-by-zero | PASS | Returns 0% if no sessions |
| A5 | Date/session filters | PASS | `daily`/`monthly` parse ISO dates; frontend passes `date` param |
| A6 | CSV/Excel/PDF exports | PASS (manual) | Use `openpyxl`, `reportlab`; headers correct; auth required; tested via API |
| A7 | Authorization on exports | PASS | All exports require `get_current_user` |

## 8. Incomplete / TODO Features
| Feature | Status | Notes |
|---|---|---|
| Special attendance / OCR / NLP | Scaffolded only (`special_attendance.py` stub) | Not shown as complete in UI — PASS (honest) |
| Seminar import / NL queries | Stub `parse_nl_query` rule-based | Not exposed in UI — PASS |
| ESP32-CAM adapter | `OpenCVCamera` + `ESP32Camera` exists | Not tested without hardware — documented |
| Alembic migrations | Listed but no `migrations/` | Not needed for SQLite MVP — WARN |

## 9. Project Structure Duplication
| # | Issue |
|---|---|
| D1 | Duplicate authoritative dirs: `ml-engine/` (hyphen, 11 files, no __init__) vs `ml_engine/` (12 dirs, authoritative). `ml-engine/pipeline.py` is a wrapper `from ml_engine.pipeline import FacePipeline` — misleading |
| D2 | `frontend/dist/` in ZIP? Previously excluded but need ensure final ZIP excludes |
| D3 | `backend/attendance.db` in ZIP? Should be excluded (now excluded in last ZIP) |
| D4 | No redundant nested ZIP inside final archive (checked — now cleaned) |

## 10. Required Verification (Pre-Fix)
| Check | Command | Expected | Actual (2026-10-21) |
|---|---|---|---|
| Backend deps install | `pip install -r backend/requirements.txt` | OK | OK |
| Backend tests | `pytest backend/tests/test_api.py -v` | 5 passed | **5 passed** |
| DB init | `python -m app.database.init_db` | Done | Done |
| Frontend install | `npm install` | OK | OK (196 pkgs) |
| Frontend build | `npm run build` | OK | OK (696KB) after fixing TS errors |
| ML tests | `pytest ml_engine/tests/test_pipeline.py -v` | Pass | **4 passed** |
| CCTV real processing | `POST /api/cctv/.../upload-video` | Real frame detections | **FAIL — random observations** |
| Analytics avg | `GET /api/analytics/overview` | Computed avg | **FAIL — hardcoded 78.5** |
| Liveness real model | Check `ml_engine/weights/minifasnet.onnx` | Exists | **MISSING — heuristic only** |

**Verdict before fixes:** **Partially Complete** — core webcam attendance works (enrollment→recognition→duplicate prevention→approval) but CCTV uses simulated data, analytics has hardcoded value, liveness is heuristic-only without disclaimer, fallback embedding not flagged as demo-quality, and distributable contains secret `.env`.

**Next:** Phase 2 onward will fix in dependency order, preserving APIs and UI.
