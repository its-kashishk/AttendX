# Security, privacy and responsible AI

- Facial embeddings are sensitive biometric data. Obtain institutional/legal approval, an appropriate notice/consent basis, approved purpose/retention, a deletion and appeal process, and a non-biometric alternative before collection.
- Set `SECRET_KEY` (and, if used, `PAD_MODEL_PATH`/`PAD_MODEL_MANIFEST`) from a secret manager; never commit secrets, expose them to Vite, log them, or put them in URLs. Restrict access to the local database and protect backups separately.
- Passwords are hashed with **bcrypt** (≥10 chars with upper/lower/digit/symbol; ≤72 bytes). JWTs are HMAC-signed, expire after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 120), and logout revokes the token. Login rate limiting is in-memory per process; production needs shared throttling and trusted proxy settings.
- Backend role checks protect every mutating endpoint. Faculty are constrained to their own sessions; class creation needs an assignment. Admin controls master records. Student records are scoped to the student.
- Enrollment frames and live-capture frames are processed in memory and **not persisted as image files**. Only the face template (a binary embedding) plus its model version/dimension is stored. Templates are never returned by any API. Application logs omit image bytes, passwords, bearer tokens and embeddings.
- Face templates are stored as binary blobs in the SQLite file and are **not encrypted at rest** in this build (there is no `BIOMETRIC_ENCRYPTION_KEY`). Protect the machine and backup folder with OS permissions/BitLocker. Do not deploy this as-is for sensitive real-world biometric data without adding encryption-at-rest.
- Retention, biometric erasure and backups need institutional procedures. Student deactivation disables active templates and preserves attendance history. Per-student template deletion (`DELETE /api/students/{id}/face-templates`) and unknown-face purging (`purge-unknown-faces` / `DELETE /api/unknown-faces/purge`) are implemented and audited.
- Face-match confidence and liveness are signals, not identity proof. Without a validated PAD model, liveness is `PAD_UNAVAILABLE`/`PAD_UNVALIDATED`, never `LIVE`, and no automatic attendance is created. Uncertain, ambiguous or unknown faces receive no attendance. Human decisions and corrections are audited.
- CCTV observations must come from an authorized source with approved notice and retention; this project does not discover campus streams. No absence or misconduct is inferred from non-observation.
- Do not use for emotion analysis, unrelated surveillance or disciplinary conclusions.

## HTTP hardening (Phase 3)

- Baseline security headers are added to every response (`nosniff`, `DENY` framing,
  no-referrer, restrictive permissions/COOP/CORP); API and health responses add a
  deny-all CSP.
- A declared `Content-Length` over `MAX_REQUEST_SIZE_MB` (64) is rejected with 413 before a
  handler runs. Per-endpoint limits remain (CCTV uploads stream to disk with their own cap).
- Camera sources are validated before use: only `http/https/rtsp/rtsps/rtmp`, a valid host
  and port, no cloud-metadata/link-local/reserved/multicast addresses, loopback denied by
  default, optional `CAMERA_ALLOWED_HOSTS` allowlist, and bounded open/read timeouts.
- CCTV uploads are sniffed for a real MP4/MOV/AVI/MKV/WebM container; the filename
  extension alone is never trusted. Temporary files are deleted after processing.
- Residual risks: DNS rebinding can defeat a hostname allowlist; staff intentionally reach
  private LAN cameras; there is no WAF. Put the app behind TLS and a trusted proxy and
  restrict network egress (`docs/SECURITY_AUDIT_PHASE3.md`).

## Liveness and presentation-attack safeguards

The webcam challenge is a randomized temporal head-movement prompt, not proof of a live person. A signed receipt is bound to the user and session, expires quickly, and is consumed once in the current API process. This in-memory consume state is not safe for multi-worker deployment; use Redis or database atomic consumption before horizontal scaling. PAD scores are marked unvalidated and cannot satisfy the `LIVE` approval gate. CCTV remains passive and cannot request a random challenge. The only supported path for attendance finalization from these experimental suggestions is independent faculty `MANUAL_VERIFY` with a specific reason; ordinary biometric `APPROVE` remains blocked unless a separately validated future system explicitly produces a trusted `LIVE` state.
