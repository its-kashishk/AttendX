# Architecture

## Webcam-first flow

Browser `getUserMedia` → canvas → base64 → FastAPI → shared `FacePipeline` → DB → React

## Components

- **Frontend:** React + Vite + TypeScript + Tailwind + Recharts; MediaDevices for capture, Axios client.
- **Backend:** FastAPI, SQLAlchemy + SQLite, JWT (bcrypt), RBAC, Alembic-style additive migrations.
- **Shared ML engine (`ml_engine/`):** genuine YuNet detection → 5-landmark alignment → quality gates → SFace 128-D embeddings → cosine matching with ambiguity rejection. Fail-closed PAD policy. Camera providers (webcam / ESP32-CAM / RTSP / mock). No fallback embeddings.
- **CCTV:** separate checkpoint scheduler, four windows, pending suggestions + faculty approval (the only path to a final record).

## Data flow and decisions

- Enrollment/recognition/CCTV share one `FacePipeline` instance (`backend/app/services/ml_runtime.py`), so the same model version is used everywhere.
- Only templates whose `model_version` and `embedding_dim` match the current model are loaded into the gallery.
- One eligibility function (`backend/app/services/attendance_eligibility.py`) decides automatic webcam attendance: genuine model, valid hash-bound calibration artifact (`backend/app/services/calibration.py`), one good-quality recognized face above threshold, `LIVE` liveness from a validated PAD, active owned session, student in section, no duplicate. Failures return explicit reason codes; manual and faculty-approved CCTV paths bypass this gate.
- The PAD artifact is loaded through ONNX Runtime with SHA-256 and IO validation; its sidecar manifest keeps preprocessing/class mapping/evaluation/approval flags false until proven, so the shipped model never produces `LIVE`. Without a validated PAD, liveness stays `PAD_UNAVAILABLE`/`PAD_UNVALIDATED` and no automatic record is created.
- HTTP hardening lives in `backend/app/core/middleware.py` (security headers, declared-body ceiling); camera-source validation blocks SSRF-style targets and bounds network timeouts.
- Unknown/ambiguous detections can be logged as non-biometric metadata (no image/embedding/identity).

## DB relations

Users 1–N Sessions, Students 1–N FaceTemplates, Sessions 1–N Checkpoints 1–N Observations, Sessions 1–N AttendanceRecords unique(student,session), Suggestions, AuditLogs, UnknownFaceEvents (metadata only).

## Security

All protected endpoints check JWT + role. Embeddings are never returned to the frontend. Critical actions are audited. Camera credentials are stripped from reported sources.

## Ownership

- ML engineer: `ml_engine/` (detection, alignment, quality, embeddings, recognition, liveness, camera, CCTV video, evaluation).
- Backend/frontend: auth, DB, students, sessions, attendance, approvals, reports, UI.
- Contract: `shared-contracts/ml_backend_contract.json`.
