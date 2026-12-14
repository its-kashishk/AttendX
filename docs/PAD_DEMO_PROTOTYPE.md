## Local PAD + Face Demo (Mentor Prototype)

This repo includes a local, mentor-demoable PAD + face-recognition workflow. It is **not** a production biometric attendance system.

### What is real
- YuNet face detection (`ml_engine/checkpoints/face_detection_yunet_2023mar.onnx`)
- 5-point landmark alignment + 112x112 crop
- FaceNox PAD ONNX inference (`ml_engine/checkpoints/pad_model.onnx`) with verified manifest/preprocess/class mapping
- SFace embedding (`ml_engine/checkpoints/face_recognition_sface_2021dec.onnx`) + cosine matching / unknown / ambiguity rejection
- FastAPI backend + React/Vite frontend

### Safety / honesty (must read)
- `PAD_VALIDATED` is **unset**.
- `evaluation.accepted=false` and `deployment.approved=false` in `ml_engine/checkpoints/pad_model.onnx.json`.
- No production `backend/calibration/pad_validation.json` is present.
- The demo shows **real model-derived PAD scores** as `PAD_SCORE_UNVALIDATED` (advisory only). It **never** translates them into `LIVE` or validated attendance eligibility.
- The demo preview endpoint stores rows **in memory only** and **never writes** to `backend/attendance.db`.
- Because PAD is unvalidated, the preview UI always shows attendance eligibility as **blocked by PAD validation gate**.
- Existing production/manual/CCTV/automatic-attendance restrictions remain unchanged.

### Windows run (local)
Prereqs: Python 3.10-3.12, Node 18+, webcam. Use the repo venv.

1. Backend env (one time):
   - `cd backend`
   - if no venv: `python -m venv ..\venv`
   - `..\venv\Scripts\python.exe -m pip install -r requirements.txt`
   - copy `backend\.env.example` to `backend\.env` and set a strong `SECRET_KEY` (32+ chars)
   - run migrations/init as project docs require (`python -m app.cli ...` per your setup)
2. Start backend:
   - `cd D:\Kashish-Project\AttendAI-main\AttendAI-main`
   - `venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --app-dir backend`
3. Start frontend:
   - `cd frontend`
   - `npm install`
   - `npm run dev`
4. Open `http://localhost:5173`, sign in, go to **Live PAD Demo**.

### Demo flow
1. Start camera (allow browser permission).
2. Click **Scan frame** (or enable Auto).
3. Observe: face bbox/landmarks, quality, PAD bona-fide/spoof scores (advisory), identity match/candidates, decision.
4. The attendance preview log records an in-memory blocked preview row; no DB write occurs.

### Camera troubleshooting
- Use `http://localhost:5173` (not file://). Browser camera needs a secure context; localhost is allowed.
- If camera is denied: browser site settings -> Camera -> Allow for localhost, then reload.
- If device not listed: close other apps using camera (Teams/Zoom), then refresh devices.
- If backend says model unavailable: ensure `ml_engine/checkpoints/face_detection_yunet_2023mar.onnx` and `face_recognition_sface_2021dec.onnx` exist.
- If PAD shows unavailable/error: ensure `ml_engine/checkpoints/pad_model.onnx` and `pad_model.onnx.json` exist and were not modified.
- If CORS/API errors: confirm backend is on `127.0.0.1:8000` and `VITE_API_URL` matches.

### PAD model requirements
- Model: `ml_engine/checkpoints/pad_model.onnx` (FaceNox FP32, SHA-256 pinned in manifest).
- Manifest: `ml_engine/checkpoints/pad_model.onnx.json` (input/output/preprocess/class mapping).
- Do not claim accuracy/production readiness without a consented, identity-disjoint local evaluation and approved validation artifact.

### API (demo)
- `GET /api/recognition/status` - model/PAD/calibration status (includes `demo_preview` metadata).
- `POST /api/recognition/demo-preview` body `{ "image": "<base64 data URL or base64>" }` - runs real pipeline; returns PAD advisory scores + identity + blocked preview decision; stores in-memory only.
- `GET /api/recognition/demo-preview` - list in-memory preview rows.
- `POST /api/recognition/demo-preview/reset` - clear in-memory preview rows.

Production recognition endpoint remains `POST /api/recognition/recognize` (unchanged safety gates).
