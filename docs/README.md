# AttendAI Documentation Index

## Project overview
AttendAI is a local, Windows-first college/minor-project attendance platform (FastAPI + SQLAlchemy/SQLite backend, React + TypeScript + Vite frontend, OpenCV/ONNX Runtime face pipeline). The repository evidence shows an evolution from an initial audit baseline (Phase 1, archived evidence) through backend/security hardening (Phase 2), a genuine face-recognition pipeline (Phase 3), PAD provenance/preprocessing/validation-gate work (Phase 4), PAD evaluation-readiness auditing (Phase 4A), and a local mentor-demo PAD+face prototype integration (Phase 5 prototype, advisory/unvalidated).

**Current verified safety state (repository evidence):**
- `PAD_VALIDATED` is unset/false by default (environment-controlled; no production validation artifact present).
- No production `backend/calibration/pad_validation.json` exists (only `backend/calibration/pad_validation.example.json`).
- PAD manifest `ml_engine/checkpoints/pad_model.onnx.json`: `evaluation.accepted=false`, `deployment.approved=false`.
- PAD scores may be shown only as **advisory/unvalidated** (`PAD_SCORE_UNVALIDATED`) when artifact integrity/preprocessing/class mapping are verified; they are **never** translated into `LIVE` or validated attendance eligibility.
- Automatic attendance is **disabled/fail-closed** without validated PAD + valid calibration/approval evidence.
- Demo attendance preview is **in-memory only** and **never writes** to the real attendance database (`backend/attendance.db`).
- Real PAD data collection, evaluation, deployment approval, and production activation remain pending required authorization/evidence.

## Phase-wise documentation (chronological)

| Phase | Document | Status (evidence-based) | Notes |
|---|---|---|---|
| Phase 1 - Audit baseline | [PHASE1_AUDIT_BASELINE.md](PHASE1_AUDIT_BASELINE.md) | Documented from archived evidence | Original audit/checklist/verification artifacts are superseded and preserved in `archive/`. |
| Phase 2 - Backend/DB/security hardening | [PHASE2_BACKEND_DB_SECURITY_HARDENING.md](PHASE2_BACKEND_DB_SECURITY_HARDENING.md) | Implemented/verified per Phase 2 reports | Consolidates root Phase 2 implementation/test reports; no new code changes in this documentation task. |
| Phase 3 - Genuine face pipeline + audit | [PHASE3_GENUINE_PIPELINE.md](PHASE3_GENUINE_PIPELINE.md) | Implemented/partially verified/blocked items (see doc) | Detailed audit: [PHASE3_AUDIT.md](PHASE3_AUDIT.md). |
| Phase 4 - PAD provenance, preprocessing, validation gate | [PHASE4_PAD_PROVENANCE_AND_GATE.md](PHASE4_PAD_PROVENANCE_AND_GATE.md) | Provenance/preprocess/mapping verified; evaluation/approval blocked | Detailed readiness: [PHASE4_READINESS.md](PHASE4_READINESS.md). Recovery evidence: [PAD_RECOVERY_INVESTIGATION.md](PAD_RECOVERY_INVESTIGATION.md). |
| Phase 4A - PAD evaluation readiness audit | [PHASE4A_EVALUATION_READINESS_AUDIT.md](PHASE4A_EVALUATION_READINESS_AUDIT.md) | Audit complete; real evaluation still blocked | No real evaluation data collected; no validation/approval artifacts created. |
| Phase 5 - Local PAD+Face demo prototype (advisory) | [PHASE5_LOCAL_PAD_DEMO_PROTOTYPE.md](PHASE5_LOCAL_PAD_DEMO_PROTOTYPE.md) | Implemented for local demo; PAD remains unvalidated | Demo uses real model inference but is advisory-only; no real attendance DB writes. |

## Subphase / evidence documents

- [PAD_RECOVERY_INVESTIGATION.md](PAD_RECOVERY_INVESTIGATION.md) - PAD upstream provenance/byte-identity/parity evidence.
- [PAD_MODEL_INSPECTION.md](PAD_MODEL_INSPECTION.md) - ONNX artifact structural inspection.
- [PAD_PREPROCESSING.md](PAD_PREPROCESSING.md) - verified preprocessing/class-mapping specification.
- [PAD_EVALUATION.md](PAD_EVALUATION.md) - evaluation framework/runbook (no real evaluation evidence).
- [CALIBRATION.md](CALIBRATION.md) - recognition calibration artifact requirements.
- [provenance/facenox_v1.0.0.json](provenance/facenox_v1.0.0.json) - machine-readable PAD provenance record.

## Evaluation and audit documents

- [PHASE3_AUDIT.md](PHASE3_AUDIT.md)
- [SECURITY_AUDIT_PHASE3.md](SECURITY_AUDIT_PHASE3.md)
- [PHASE4_READINESS.md](PHASE4_READINESS.md)
- [PHASE4A_EVALUATION_READINESS_AUDIT.md](PHASE4A_EVALUATION_READINESS_AUDIT.md)
- [PAD_EVALUATION.md](PAD_EVALUATION.md)

## Architecture and API documentation

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [API.md](API.md)
- [ml-pipeline.md](ml-pipeline.md)
- [HARDWARE.md](HARDWARE.md)

## Setup and execution guides

- Root: [../README.md](../README.md)
- [../WINDOWS_SETUP_GUIDE.md](../WINDOWS_SETUP_GUIDE.md)
- [../DATABASE_MIGRATION_GUIDE.md](../DATABASE_MIGRATION_GUIDE.md)
- [DEPLOYMENT.md](DEPLOYMENT.md)
- [PAD_DEMO_PROTOTYPE.md](PAD_DEMO_PROTOTYPE.md)
- [TESTING.md](TESTING.md)

## Project status / reports (root)

- [../PROJECT_STATUS.md](../PROJECT_STATUS.md)
- [../PHASE_2_IMPLEMENTATION_REPORT.md](../PHASE_2_IMPLEMENTATION_REPORT.md)
- [../PHASE_2_TEST_REPORT.md](../PHASE_2_TEST_REPORT.md)
- [../SECURITY_NOTES.md](../SECURITY_NOTES.md)

## Archive (superseded/historical)

- [archive/AUDIT_CHECKLIST.md](archive/AUDIT_CHECKLIST.md) (superseded)
- [archive/VERIFICATION.md](archive/VERIFICATION.md) (superseded)
- [archive/FINAL_VERIFICATION.md](archive/FINAL_VERIFICATION.md) (superseded)
- [archive/api-foreign-stale-contract.md](archive/api-foreign-stale-contract.md)

## Current prototype status

- **Working local demo (advisory):** real camera frame -> YuNet detection -> 5-landmark/112x112 alignment -> real FaceNox PAD ONNX inference (advisory scores) -> SFace embedding -> cosine matching/unknown/ambiguous handling -> decision/preview UI.
- **Not production-ready:** PAD is unvalidated; no PAD validation artifact; no calibration-approved automatic attendance; no real PAD evaluation evidence; demo preview is in-memory only and blocked by PAD validation gate.

## Known limitations and pending work

- Real PAD evaluation is blocked: no consented, identity-disjoint PAD dataset/scores; no approved/versioned institutional criteria; no named approver/authorization reference/expiry; no signing-key custody; no real evaluation run.
- Recognition calibration artifact for this deployment is not installed (deployment-specific).
- Runtime PAD threshold binding is UNVERIFIED (evaluation-selected threshold not wired to runtime two-threshold liveness policy; runtime remains fail-closed).
- ESP32-CAM/CCTV real hardware not verified on site (adapters/probe exist; mock-tested).
- No production accuracy/FAR/FRR/APCER/BPCER/ACER claim is made.

## Documentation audit note (this task)
This index and missing phase documents were added as a documentation-only audit/consolidation pass. No application source code, tests, models, database files, or PAD/attendance safety configuration were modified by this documentation task.
