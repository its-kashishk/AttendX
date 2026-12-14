# Deployment and Operations

Status: **local, Windows-first reference deployment**. This is not a hardened internet
service. Follow every prerequisite below before using real biometric data.

## 1. Prerequisites (blocking for real use)

- Institution/legal approval, notice and consent basis for biometric processing, a defined
  purpose and retention period, a deletion/appeal procedure, and a non-biometric
  alternative.
- A **validated PAD model** (provenance, preprocessing, class mapping, evaluation) and a
  **calibration artifact** for the recognition threshold. Without both, automatic webcam
  attendance stays disabled by design and faculty confirm manually.
- TLS termination and a reverse proxy (nginx/Caddy/IAP) in front of the app; do not expose
  Uvicorn directly to the network.
- Encrypted disk/backups for `backend/attendance.db` (templates are not encrypted at
  rest in this build).
- A shared rate-limit / receipt store (e.g. Redis) before running multiple workers.

## 2. Configuration

`backend/.env` (never commit; created by `setup.bat` or `python -m app.cli init-env`):

| Variable | Required | Notes |
|---|---|---|
| `SECRET_KEY` | yes | ≥32 random chars; refused if missing/known-default |
| `APP_ENV` | recommended | `production` in production |
| `DATABASE_URL` | no | defaults to the SQLite file in `backend/` |
| `CORS_ORIGINS` | yes in prod | exact frontend origin(s), comma-separated |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | no | 5–1440, default 120 |
| `RECOGNITION_CALIBRATION_PATH` | no | default `backend/calibration/recognition_calibration.json` |
| `RECOGNITION_THRESHOLD` | no | persisted runtime value is authoritative |
| `MAX_UPLOAD_SIZE_MB` / `MAX_REQUEST_SIZE_MB` | no | CCTV upload / declared body ceiling |
| `CAMERA_ALLOWED_HOSTS` | recommended | comma-separated camera hosts |
| `CAMERA_ALLOW_LOOPBACK` | local only | leave unset in production |
| `CAMERA_OPEN_TIMEOUT_MS` / `CAMERA_READ_TIMEOUT_MS` | no | clamped 1000–60000 |
| `UNKNOWN_FACE_RETENTION_DAYS` / `COOLDOWN_SECONDS` | no | metadata-only queue |
| `PAD_VALIDATED` | **do not set** | only after a genuine approved evaluation |

`PAD_MODEL_PATH` / `PAD_MODEL_MANIFEST` select the PAD artifact; the bundled copy is
loaded but unvalidated.

## 3. Install and migrate

```powershell
# one-time (needs internet): venv, deps, models, DB backup+upgrade, frontend deps
.\setup.bat

# or manually
cd backend
.\venv\Scripts\python.exe -m app.cli init-env        # writes .env with a random secret
.\venv\Scripts\python.exe -m app.cli migrate          # backs up, then upgrades
.\venv\Scripts\python.exe -m app.cli create-admin
```

The migration chain is `0001_baseline → 0002_phase2 → 0003_unknown_faces`. **Never delete
or reset `backend/attendance.db`.** Backups live in `backend/backups/`; restore is
documented in `DATABASE_MIGRATION_GUIDE.md`. `python -m app.cli check` verifies schema and
foreign keys.

## 4. Run

```powershell
.\start_application.bat          # starts backend + frontend
# or individually: start_backend.bat / start_frontend.bat
```

- Backend: `http://127.0.0.1:8000` (docs at `/docs`, health at `/api/health`).
- Frontend (dev): `http://localhost:5173`; production build in `frontend/dist`.
- Bind the API to `127.0.0.1` and proxy through TLS; set `CORS_ORIGINS` to the public
  origin only.

## 5. Health and gates

`GET /api/health` and `GET /api/recognition/status` report:

- model readiness and PAD state (`configured_unvalidated`, `unavailable`, …),
- calibration state (`CALIBRATION_UNAVAILABLE`/`CALIBRATION_INVALID`/`CALIBRATION_VALID`),
- `automatic_attendance_enabled` (only true with a valid calibration **and** validated PAD),
- template compatibility counts.

A healthy deployment with unvalidated PAD is expected to show `automatic_attendance_enabled:
false`. That is correct behaviour, not an outage.

## 6. Installing a calibration artifact

Follow `CALIBRATION.md`. In short: run a real, consented, identity-disjoint evaluation,
produce `evaluation_report.json`, then write `recognition_calibration.json` bound to the
SFace version/checksum, the live threshold, the report SHA-256 and an approval window.
`recognition_calibration.example.json` is a **template**, not a valid artifact. Changing
the threshold, model or report invalidates approval by design. Optionally set
`CALIBRATION_SIGNING_KEY` and add an HMAC `signature`.

## 7. Backup, restore and upgrades

- Take a backup before every upgrade (`python -m app.cli migrate` also backs up).
- Verify a restore on a copy before relying on it.
- Re-run the test suite after upgrading dependencies:
  ```powershell
  cd backend; ..\venv\Scripts\python.exe -m pytest tests -q; cd ..
  .\venv\Scripts\python.exe -m pytest ml_engine\tests -q
  cd frontend; npm run typecheck; npm run lint; npm run build
  ```
- Re-enroll students after any embedding-model change; incompatible templates are ignored
  and reported, never silently compared.

## 8. Scaling and hardening checklist

- [ ] TLS + reverse proxy; API not directly exposed.
- [ ] `APP_ENV=production`, unique `SECRET_KEY`, exact `CORS_ORIGINS`.
- [ ] Encrypted disk + off-host encrypted backups; tested restore.
- [ ] Camera allowlist; camera VLAN; no metadata endpoints reachable.
- [ ] PAD validated and calibration artifact approved (or keep automatic attendance off).
- [ ] Shared rate-limit/consume store before multiple workers.
- [ ] Log/monitoring review; no biometrics or secrets in logs.
- [ ] Documented retention, deletion and appeal process in operation.
