# AI-Based Face Recognition Attendance Management System

College minor project. A local, Windows-first attendance platform: FastAPI + SQLAlchemy/SQLite backend, React + TypeScript + Vite frontend, OpenCV / ONNX Runtime face pipeline.

**Current status (Phase 4 PAD recovery):** the runtime uses the real OpenCV Zoo **YuNet** detector and **SFace** embedder (128-D, 112×112 aligned crops), with version-pinned templates, unknown/ambiguous rejection, per-image enrollment feedback, a privacy-preserving unknown-face log, and a camera-provider layer (webcam / ESP32-CAM / RTSP / mock). The supplied `pad_model.onnx` is byte-identical to the FaceNox v1.0.0 FP32 release asset, and its inference preprocessing and class mapping are verified with exact parity tests. It has **no local evaluation and no deployment approval**, so it still produces `PAD_UNVALIDATED` and **never returns LIVE**. Automatic attendance requires both a **validated PAD model** and a **hash-bound recognition-calibration artifact**, neither of which exists for this deployment; recognition is advisory and faculty confirm attendance manually. Manual attendance, sessions, CCTV checkpoint review, reports and analytics work. See [PROJECT_STATUS.md](PROJECT_STATUS.md) and [docs/PHASE4_READINESS.md](docs/PHASE4_READINESS.md).

### Honest limits

- **The supplied PAD artifact is unvalidated.** Its provenance, preprocessing and class mapping are verified, but it has no local evaluation and no hash-bound approval, so it produces `PAD_UNVALIDATED`, never `LIVE`. See [docs/PAD_RECOVERY_INVESTIGATION.md](docs/PAD_RECOVERY_INVESTIGATION.md) and [docs/PAD_MODEL_INSPECTION.md](docs/PAD_MODEL_INSPECTION.md).
- **No calibration artifact is installed.** Automatic attendance additionally requires a hash-bound, approved threshold calibration; without it the gate returns `CALIBRATION_UNAVAILABLE`. See [docs/CALIBRATION.md](docs/CALIBRATION.md).
- **No accuracy claim is made.** Threshold calibration and PAD evaluation need a consented, identity-disjoint dataset that is not part of this repository.
- **ESP32-CAM/CCTV hardware is not present here.** The provider adapters and probe endpoint are implemented and tested with a mock source; real cameras must be verified on site.
- Templates created by the old fallback model are ignored. Re-enroll those students after upgrading.

## Prototype screenshots

The following screenshots show the working prototype's sign-in, workspace, student, enrollment, attendance-review, analytics, and camera-demo screens.

### Sign-in and workspace dashboard

![AttendX sign-in screen](assets/screenshots/sign-in.png)

*AttendX sign-in screen for accessing the attendance workspace.*

![AttendX admin dashboard](assets/screenshots/dashboard.png)

*Workspace dashboard showing an attendance overview and navigation.*

### Student directory and face enrollment

![AttendX student directory](assets/screenshots/student-directory.png)

*Student directory with search and filters, record summaries, and enrollment status.*

![AttendX face enrollment screen](assets/screenshots/face-enrollment.png)

*Face-enrollment screen with camera preview, captured images, and per-image acceptance feedback.*

### Attendance review and analytics

![AttendX low-attendance report](assets/screenshots/low-attendance.png)

*Low-attendance results with threshold, course, and section filters.*

![AttendX attendance analytics](assets/screenshots/analytics.png)

*Attendance analytics showing daily trends, student distribution, and section averages.*

### Live PAD demo

![AttendX live camera and PAD advisory screen](assets/screenshots/live-pad-demo.png)

*Live camera preview with identity-match and PAD advisory information alongside the attendance decision state.*

## Quick start (Windows)

1. Install Python 3.10–3.12 and Node.js 18+.
2. Double-click `setup.bat` (one time; needs internet). It creates the virtual environment, installs packages, writes `backend\.env` with a random secret, downloads/verifies the YuNet + SFace models, creates/upgrades the database (backing it up first) and installs frontend packages. You can re-verify models any time with `download_models.bat`.
3. Create the first administrator (PowerShell):
   ```powershell
   cd backend
   .\venv\Scripts\Activate.ps1
   python -m app.cli create-admin
   ```
4. Double-click `start_application.bat`, then open http://localhost:5173.

Details, troubleshooting and shutdown: [WINDOWS_SETUP_GUIDE.md](WINDOWS_SETUP_GUIDE.md).

## Documents

| Document | Purpose |
|---|---|
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | Requirement traceability matrix and what is verified |
| [docs/PHASE3_AUDIT.md](docs/PHASE3_AUDIT.md) | Phase 3 code/security audit and findings |
| [docs/PAD_RECOVERY_INVESTIGATION.md](docs/PAD_RECOVERY_INVESTIGATION.md) | Provenance recovery: byte identity, upstream inference code, parity proof |
| [docs/PAD_MODEL_INSPECTION.md](docs/PAD_MODEL_INSPECTION.md) | What the supplied ONNX artifact is and is not; raw inspection evidence |
| [docs/PAD_EVALUATION.md](docs/PAD_EVALUATION.md) / [docs/PAD_PREPROCESSING.md](docs/PAD_PREPROCESSING.md) | PAD evaluation framework and the verified preprocessing specification |
| [docs/PHASE4_READINESS.md](docs/PHASE4_READINESS.md) | Phase 4 status labels and remaining approval/deployment gate |
| [docs/CALIBRATION.md](docs/CALIBRATION.md) | Recognition calibration artifact schema and activation |
| [docs/SECURITY_AUDIT_PHASE3.md](docs/SECURITY_AUDIT_PHASE3.md) | Security findings and residual risks |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) / [docs/HARDWARE.md](docs/HARDWARE.md) | Deployment, operations and camera hardware |
| [PHASE_2_IMPLEMENTATION_REPORT.md](PHASE_2_IMPLEMENTATION_REPORT.md) | Every Phase 1 audit finding (C1–C20) and what was done |
| [PHASE_2_TEST_REPORT.md](PHASE_2_TEST_REPORT.md) | Tests actually run and their results |
| [DATABASE_MIGRATION_GUIDE.md](DATABASE_MIGRATION_GUIDE.md) | Upgrading an existing database safely, backups, restore |
| [SECURITY_NOTES.md](SECURITY_NOTES.md) | Authentication, authorization, privacy, biometric retention |
| [WINDOWS_SETUP_GUIDE.md](WINDOWS_SETUP_GUIDE.md) | Install, start, stop, troubleshoot |
| `docs/` | Architecture, API and future-scope notes; `docs/archive/` holds superseded files |

## Layout

```
backend/            FastAPI app (app/), Alembic migrations (migrations/), tests (tests/)
frontend/           React + TypeScript + Vite
ml_engine/          Genuine face pipeline: YuNet detection, 5-point alignment, SFace embeddings,
                    matching, PAD policy, camera providers (webcam/ESP32/RTSP/mock)
scripts/            seed_demo.py (optional fictitious data), download_models.py (verify weights),
                    inspect_pad_model.py (offline PAD artifact inspection)
*.bat               Windows setup / start / model-download / backup scripts
```

## Tests

```powershell
# setup.bat creates backend\venv; any interpreter with backend\requirements.txt works
cd backend
.\venv\Scripts\python.exe -m pytest tests -q
cd ..
.\backend\venv\Scripts\python.exe -m pytest ml_engine\tests -q
cd frontend
npm run typecheck
npm run lint
npm run build
```
Tests always use their own temporary database and never touch `backend\attendance.db`.
