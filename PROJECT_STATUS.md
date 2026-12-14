# Project Status — Phase 3 genuine pipeline

Status key: **IV** implemented and verified (automated test evidence) · **INV** implemented, not verified · **P** partial · **M** missing · **B** blocked by external dependency · **F** future scope.
"Evidence" names a test file in `backend/tests/` or `ml_engine/tests/`. Automated suites pass on this machine: **115 backend tests passed (2 skipped)**, **54 ML tests passed (1 skipped)**, frontend `typecheck`, `lint` (0 problems) and production `build` succeed. Windows `.bat` scripts and the browser UI were not executed here. The repository's `backend\attendance.db` was upgraded to `0003_unknown_faces` after an automatic backup; its rows were preserved. The supplied `pad_model.onnx` is byte-identical to the FaceNox v1.0.0 FP32 release asset; its provenance, inference preprocessing and class mapping are verified, but it has **no local evaluation and no deployment approval**, so PAD remains unvalidated (see `docs/PAD_RECOVERY_INVESTIGATION.md`, `docs/PHASE4_READINESS.md`).

Phase 3 deliverables are also labelled **VERIFIED / IMPLEMENTED / PARTIALLY VERIFIED / BLOCKED / NOT IMPLEMENTED** in [docs/PHASE3_AUDIT.md](docs/PHASE3_AUDIT.md#phase-3-deliverable-status-required-labels). Phase 4 PAD provenance/parity/validation-gate status is in [docs/PHASE4_READINESS.md](docs/PHASE4_READINESS.md).

## Phase 3 acceptance criteria (this revision)

| Criterion | Met? | Evidence / note |
|---|---|---|
| Genuine pretrained detector | Yes | YuNet 2023mar ONNX loads; `test_genuine_pipeline.py` |
| Genuine pretrained embedder, 128-D | Yes | SFace 2021dec; unit-length, deterministic; same test file |
| No fallback/random embeddings anywhere | Yes | `FaceEmbedder` raises `ModelUnavailableError`; `test_missing_model_fails_closed_without_fallback` |
| Same model version for enroll and match | Yes | templates filtered by `model_version` + `embedding_dim`; incompatible templates reported in `/api/recognition/status` |
| Multi-image enrollment with per-image feedback | Yes | `POST /api/students/{id}/enroll` returns `results[]`; rejects duplicate/multi-face/quality failures; `test_enrollment_reports_each_rejected_image` |
| Unknown + ambiguous rejection | Yes | `IdentityMatcher` requires threshold and margin; tests |
| Unknown-face logging with privacy rules | Yes | metadata only, no image/embedding/candidate identity, cooldown + retention purge; `test_unknown_faces.py` |
| Liveness cannot be faked by heuristics | Yes | PAD policy returns `PAD_UNAVAILABLE`/`PAD_UNVALIDATED`, never `LIVE` without validated PAD; `test_anti_spoofing.py`, `test_pad_preprocess.py`, `test_pad_validation.py` |
| Automatic attendance fails closed | Yes | one eligibility gate requires valid calibration + validated PAD + quality + recognized + active owned session + no duplicate; `test_attendance_eligibility.py` |
| Threshold calibration is enforced, not just stored | Yes | hash-bound artifact validator (`calibration.py`, `test_calibration.py`); missing/invalid ⇒ no automatic attendance |
| PAD artifact is inspected before trust | Yes | byte identity, provenance, preprocessing parity and class mapping verified; evaluation/approval withheld (`docs/PAD_MODEL_INSPECTION.md`, `test_pad_provenance.py`, `test_pad_upstream_parity.py`) |
| Camera providers (webcam/ESP32/RTSP/mock) | Yes (mock verified) | `ml_engine/camera/provider.py`; `/api/cameras/probe`; `test_cameras.py`. Real hardware not available here. |
| Safe additive migration | Yes | `0003_unknown_faces` creates one table; `test_models_match_migrated_schema`, legacy-preservation tests |
| Tests / typecheck / lint / build | Yes | counts above; `npm run lint` 0 problems |

## Phase 2 acceptance criteria

| Criterion | Met? | Evidence / note |
|---|---|---|
| Existing application data preserved | **Method verified; your file not yet migrated** | `test_migration_preserves_legacy_data` (synthetic DB). The upload contained no database. Back up your `backend\attendance.db` and run `python -m app.cli migrate` |
| Tests cannot delete the production database | Yes | `conftest.py` guard + isolated DBs; no `attendance.db` after runs |
| `.env` works | Yes | `test_env_file_is_loaded` |
| Unsafe default JWT secret refused | Yes | tests + live start attempt |
| Role and ownership checks in backend | Yes | `test_authorization.py` |
| Students cannot perform admin operations | Yes | same |
| Faculty cannot access another faculty's resources | Yes | same |
| Migrations preserve data | Yes (synthetic) | `test_database.py` |
| SQLite foreign keys enabled | Yes | test + `cli check` |
| Session transitions enforced | Yes | `test_sessions.py` |
| Percentages correct | Yes | `test_attendance_percentage.py` |
| CCTV outcomes validated and stored | Yes (API path) | `test_cctv.py`; video path needs a model |
| Approved suggestions immune to re-aggregation | Yes | `test_approval_is_only_path…` |
| Only authorised approval creates CCTV attendance | Yes | same |
| Demo credentials and auto-reseeding removed | Yes | no prefill; seed is opt-in; `start.bat` removed |
| Reports respect permissions and filters | Yes | `test_reports_and_models.py`, `test_faculty_export_contains_only_own_scope` |
| Tests pass on an isolated temp DB | Yes | current: 115 backend + 54 ML passed (2 + 1 skipped) |
| TypeScript check, lint and production build | Yes | `typecheck` 0, `lint` 0 problems, `build` ok |
| Documentation reflects what was verified | Yes | this file and the test report |

**Not met / still open:** Windows verification of the `.bat` scripts; browser verification of the frontend; real ESP32-CAM/CCTV hardware; a local PAD evaluation and approved hash-bound PAD validation artifact; a consented evaluation dataset and a real calibration artifact (thresholds/accuracy/PAD metrics are not measured). Automatic attendance therefore stays disabled; manual and faculty-approved CCTV attendance work.

## Requirement traceability matrix

| Req | Requirement | Status | Evidence / note |
|---|---|---|---|
| F1 | Dashboard from DB (scoped, filterable) | INV | overview average tested; charts/filters not browser-tested |
| F2 | Student management | IV | `test_admin_student_management` |
| F3 | Database-based attendance | IV | FK/unique/migration tests |
| F4 | Daily / monthly / student / section views | IV | `test_daily_and_monthly_reports`; section views via filters |
| F5 | Attendance percentage | IV | `test_attendance_percentage.py` |
| F6 | Low-attendance alerts, configurable | INV | endpoint excludes no-data students (tested); threshold setting UI untested |
| F7 | Unknown face detection and logging | IV | unknown/ambiguous rejected and logged as non-biometric metadata; `test_unknown_faces.py` |
| F8 | Search and filters | INV | attendance filters tested; student search tested once; UI untested |
| F9 | Admin/faculty login, RBAC | IV | `test_security_config.py`, `test_authorization.py` |
| F10 | Face registration (multiple images) | IV | 3–10 images, per-image accept/reject, genuine model required; `test_enrollment_reports_each_rejected_image` |
| F11 | Session management | IV | `test_sessions.py` |
| F12 | Manual correction with authorization | IV | `test_correction_requires_owner_and_reason` |
| F13 | Audit log | IV | login, correction, CCTV review entries tested; actor, reason, time recorded |
| F14 | Duplicate prevention | IV | `test_duplicate_attendance_rejected` |
| F15 | Entry/exit tracking | M | unchanged; spec says subject to workflow |
| F16 | Reports CSV/Excel/PDF | IV | all rows, filters, names, metadata |
| F17 | Analytics trends/section/distribution | INV | endpoints implemented, only overview tested |
| F18 | Live attendance screen | INV | page implemented; not browser-tested |
| F19 | Recognition confidence stored | IV | score/threshold/model version stored on webcam records and returned as advisory |
| F20 | Camera selection (webcam / ESP32-CAM / RTSP / mock) | IV (adapters), hardware INV | provider catalogue + probe tested with mock; real devices not available |
| M1 | Face detection | IV | YuNet 2023mar ONNX, multi-face aware |
| M2 | Alignment | IV | five-landmark similarity transform to 112×112 (matches SFace alignCrop) |
| M3 | Quality assessment | IV | size, blur, exposure, contrast, roll/yaw gates; rejected crops never embedded |
| M4 | Pretrained embedding | IV | SFace 128-D, L2-normalised, no fallback |
| M5 | Identity matching | IV | best template per identity, version-safe gallery, tests |
| M6 | Unknown rejection, calibrated threshold | P | threshold bounded/persisted and near-ties rejected; local calibration still needs a consented dataset |
| M7 | Enrollment pipeline | IV | genuine pipeline, 3–10 images, duplicate rejection, per-image feedback |
| M8 | Attendance decision gates | IV (fail-closed) | genuine model + valid calibration + quality + recognized + LIVE + session/roster/duplicate; `test_attendance_eligibility.py`, `test_unknown_faces.py`, `test_cctv.py` |
| M9 | Evaluation on held-out data | B | needs consented, identity-disjoint dataset; PAD evaluator + artifact validators implemented (`test_pad_evaluation.py`, `test_calibration.py`, `test_pad_validation.py`) |
| M10 | Pretrained anti-spoofing | P | artifact byte-identical to FaceNox v1.0.0; provenance/preprocessing/class mapping verified with exact parity; no local evaluation, no approval, so never `LIVE` (`test_anti_spoofing.py`, `test_pad_provenance.py`, `test_pad_upstream_parity.py`) |
| C-1 | Four configurable checkpoints | IV | `test_four_configured_checkpoints_with_windows` |
| C-2 | One observation per student per checkpoint | IV | unique constraint + 409 test |
| C-3 | Four outcomes incl. CAMERA_UNAVAILABLE | IV | API path + real-pipeline video path (PAD still gates PRESENT observations) |
| C-4 | 2-of-4 rule configurable, labelled prototype | IV | per-session `min_positive_checkpoints`, `policy_version` |
| C-5 | Partial-evidence review | IV | PARTIAL_EVIDENCE test |
| C-6 | Faculty approval is the only path to final record | IV | tests |
| C-7 | Authorized CCTV stream | B | provider/RTSP adapter exists; needs college authorization / feed details |
| R-1 | Hashed passwords | IV | bcrypt; policy tests |
| R-2 | Secrets out of code | IV | refusal tests |
| R-3 | Restricted CORS | INV | origins, methods, headers restricted; not exercised in a browser |
| R-4 | Biometric retention and deletion | P | explicit deletion IV; retention schedule documented, not automated |
| R-5 | No biometrics/tokens/passwords in logs | IV (audit log) | `test_audit_log_has_login_entries_without_secrets`; application stdout logs not audited |
| R-6 | Protected backups | P | backup + restore verified; backups not encrypted |
| R-7 | Manual attendance alternative | IV | manual endpoint tested; Session Attendance page |
| R-8 | Institutional consent, notice, CCTV authorization | B | institutional decision |
| R-9 | Login rate limit, logout revocation, password change | IV | tests |
| D-1 | Windows setup and start scripts | INV | written, not run on Windows |
| D-2 | Offline operation after install | INV | no cloud calls in code; not tested offline |
| X-1 | OCR/NLP special attendance, NL queries, mobile | F | unchanged |

## Definitions used by the dashboard
- **Present today**: distinct students with a `present` record in a session starting today (APP_TIMEZONE, default Asia/Kolkata).
- **Not present today**: for sessions *completed* today, active students of the session's section without a `present` record.
- **Attendance %**: attended ÷ completed sessions of the student's own section (cancelled/scheduled/active excluded; optional course/date filter); no completed sessions → "—".

## Remaining work and readiness

The genuine enrollment → recognition → attendance loop is implemented and unit/integration tested on CPU. Before real classroom use:

1. **Evaluate and approve PAD.** The installed `pad_model.onnx` is byte-identical to FaceNox v1.0.0, and its inference preprocessing/class mapping are verified with exact parity. It is still **not evaluated or approved**. Collect a consented, identity-disjoint attack dataset, run `scripts/evaluate_pad.py`, meet the institutional APCER/BPCER/ACER/ROC-AUC criteria, then write and sign `backend\calibration\pad_validation.json` and record named authorization with an expiry. Only then set `PAD_VALIDATED=1`. See `docs/PAD_EVALUATION.md`, `docs/PHASE4_READINESS.md`.
2. **Install a calibration artifact.** Collect a consented, identity-disjoint dataset, select the threshold under an institution-defined FAR/FRR ceiling, and write `backend\calibration\recognition_calibration.json` bound to the SFace checksum, live threshold and hashed report. The threshold alone is not enough. See `docs/CALIBRATION.md`.
3. **Verify hardware on site.** Exercise the ESP32-CAM/RTSP adapters with the real devices and network; the mock path is what is automated here.
4. **Re-enroll after any model change.** Old-version templates are ignored; `/api/recognition/status` reports the incompatible count.
5. **Run the Windows `.bat` scripts and the browser UI** on the target machine; they are written but not executed in automated verification.
6. **Back up and migrate** the real `backend\attendance.db` with `python -m app.cli migrate` (a backup is taken first).
