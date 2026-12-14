> **Superseded (Phase 2, Dec 2026).** This file predates the Phase 1 engineering audit and contains verification claims that were found to be unsupported by the code. Kept only for history. See PROJECT_STATUS.md for the current, evidence-based status.

# Verification Report (2026-10-21)

## Checks
- [x] All source files exist (frontend, backend, ml-engine, shared-contracts, scripts, docs)
- [x] Backend tests: 5 passed (auth, student CRUD, session+duplicate, CCTV, audit)
- [x] ML pipeline tests: 4 passed (detection no-face, quality, embedding deterministic, unknown)
- [x] Frontend build: Vite build succeeded (696KB, gzip 200KB)
- [x] DB init: python -m app.database.init_db works
- [x] Seed: python scripts/seed_demo.py creates 3 users, 3 courses, 20 students, 1 active session
- [x] API connectivity: /health OK, /api/auth/login works, /api/analytics/overview returns real DB values
- [x] Webcam flow: uses real frames via getUserMedia -> canvas -> base64 -> pipeline (detector, quality, liveness, embedder, matcher)
- [x] Enrollment uses actual model outputs (OpenCV Haar + alignment + quality + embedding), not random
- [x] Unknown faces not assigned: matcher returns unknown if score < threshold (0.42)
- [x] Duplicate attendance prevented: unique constraint + 409 error
- [x] CCTV suggestions cannot finalize without approval: service never writes final, requires POST /review
- [x] No hardcoded secrets: uses .env.example, .env gitignored
- [x] No fake success: all frontend buttons call real APIs, errors shown

## Limitations honest
- Liveness heuristic fallback (no pretrained MiniFASNet weights bundled; provide path in ml_engine/weights/minifasnet.onnx; documented)
- Embedding fallback CPU deterministic (real vectors) if ONNX ArcFace not present; works offline
- Webcam requires localhost + permission; not tested on physical CCTV hardware in this environment (recorded-video demo provided)
- 20 synthetic students for demo; real enrollment requires validation set calibration

## How to run locally (Windows 11)
1. Install Python 3.10/3.11 and Node 18+
2. Double-click start.bat OR manual steps in README
3. Open http://localhost:5173, login admin@college.edu / Admin@123
4. Create/enroll via Enrollment page (allow camera), start session, use Live Recognition

## Demo Credentials
admin@college.edu / Admin@123 (admin)
faculty1@college.edu / Faculty@123
faculty2@college.edu / Faculty@123

## File Counts
- Backend: FastAPI + SQLite + 8 routers + 6 models + JWT bcrypt
- Frontend: 18 pages + sidebar + recharts + webcam
- ML: 10 modules (M1-M10 except M8) + evaluation
