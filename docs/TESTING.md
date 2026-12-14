# Testing

## Automated

Run from the repository root. `setup.bat` creates `backend\venv`; any interpreter with `backend\requirements.txt` installed works (the commands below use it):

```powershell
# Backend (uses an isolated temp database; never touches backend\attendance.db)
cd backend
.\venv\Scripts\python.exe -m pytest tests -q
cd ..

# ML pipeline (real YuNet/SFace models in ml_engine\checkpoints)
.\backend\venv\Scripts\python.exe -m pytest ml_engine\tests -q

# Frontend
cd frontend
npm run typecheck
npm run lint
npm run build
```

Last verified on this machine: **115 backend tests passed (2 skipped)**, **54 ML tests passed (1 skipped)**, frontend `typecheck`, `lint` (ESLint, 0 problems) and production `build` succeed. `compileall` passes for `backend/app`, `backend/migrations` and `ml_engine`.

Skips: `pdfplumber` is not installed (PDF export test; install `backend\requirements-dev.txt` to enable), and one reports test skips when a genuine model *is* installed.

## What is covered

- Backend: DB constraints and additive migrations, auth/authorization, student CRUD, enrollment validation and per-image feedback, recognition validation and unknown/ambiguous handling, unknown-face privacy/cooldown/purge, session checks, duplicate prevention, percentage, audit, CCTV checkpoint aggregation and approval, camera provider probe.
- Phase 3 additions: `test_anti_spoofing.py` (artifact hash pin, IO validation, unvalidated gate, bad-output rejection), `test_calibration.py` (missing/invalid/expired/tampered/threshold-mismatch/HMAC), `test_attendance_eligibility.py` (every gate + reason-code priority), `test_recognition_status.py` (status/recognize expose calibration and keep automatic attendance off).
- Phase 4 additions: `test_pad_validation.py` (model/hash binding, verified preprocessing/mapping, complete evaluation, report/metrics/hash agreement, signature, expiry, authorization, fail-closed), `test_pad_provenance.py` (release byte identity and local hash/size), `test_pad_upstream_parity.py` (exact array equality with the vendored FaceNox v1.0.0 reference), `test_pad_evaluation.py` (known-value APCER/BPCER/ACER/ROC-AUC, identity leakage, consent, threshold selection, error policy, report pinning).
- ML (`ml_engine/tests/`): genuine model load and version, 128-D unit-length deterministic embeddings, no-fallback failure, aligner rejection, SFace crop size, ambiguity/below-threshold rejection, best-template selection, PAD never returning `LIVE`, blank/invalid-frame handling, mock camera provider and source validation/sanitization; `test_pad_preprocess.py` covers spec rejection, NCHW/RGB tensor construction, softmax validation, PAD/liveness mapping and camera SSRF/allowlist rules.

## Manual webcam acceptance

1. Start backend + frontend, log in as admin.
2. Verify the model banner reports genuine models loaded, that the supplied PAD artifact is *unvalidated*, and that both PAD and calibration are shown as reasons automatic attendance is disabled.
3. Create a course and an active session.
4. Enroll 2 students with at least 3 well-lit, frontal captures each. Confirm per-image accept/reject feedback and that fewer than 3 accepted images is rejected.
5. Live recognition: a known student → `recognized` with attendance **not** created automatically (no validated PAD, no calibration artifact). The response must include a `reason_code` and `failed_gates`. Unknown/ambiguous results never select a student.
6. Confirm unknown/ambiguous events appear in the Unknown Faces page without any image.
7. Check duplicate manual attendance is blocked.
8. CCTV: schedule 4 checkpoints, simulate, approve one suggestion → attendance created only after faculty approval.
9. Verify audit entries show actor and reason.

## ML performance

Use a held-out, identity-disjoint, consented dataset. Do not claim unmeasured accuracy. Document FAR/FRR, unknown-rejection rate and PAD APCER/BPCER/ACER with confidence intervals. No numerical accuracy claim is made in this repository.
