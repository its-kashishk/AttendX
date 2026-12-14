# ML pipeline and evaluation plan

## Implemented path

The single authoritative implementation lives in `ml_engine/` and is shared by the
backend (`backend/app/services/ml_runtime.py`). There is **no fallback or random
embedder**; if a genuine model is missing or fails to load/infer, the pipeline
fails closed with `model_unavailable` and the backend returns HTTP 503.

1. **Detection:** OpenCV `FaceDetectorYN` using OpenCV Zoo YuNet 2023mar, loaded from the pinned ONNX asset (`ml_engine/detection/detector.py`). Returns boxes, five landmarks and detector score.
2. **Alignment:** five-landmark similarity transform to a 112×112 crop (`ml_engine/alignment/aligner.py`). It reproduces OpenCV SFace `alignCrop` closely and rejects missing, degenerate or heavily rolled landmarks.
3. **Quality gate:** size, grayscale Laplacian sharpness, brightness, contrast and head-pose (roll/yaw) checks (`ml_engine/quality/assessor.py`). These are heuristic capture gates, not validated population quality limits; rejected crops are never embedded.
4. **Embedding:** SFace 2021dec 128-D unit-length feature (`ml_engine/embeddings/embedder.py`). The model version and dimension are recorded per template; only templates matching the current model version and dimension are loaded into the gallery.
5. **Matching:** best-template-per-identity cosine similarity with an explicit threshold and a near-tie ambiguity margin (`ml_engine/recognition/matcher.py`). The default `RECOGNITION_THRESHOLD=0.42` is bounded to 0.30–0.95 and admin-editable (audited); it is an application default, not a locally calibrated setting. Near ties within the ambiguity margin are rejected as `ambiguous`.
6. **Unknown / ambiguous:** no embedding, score below threshold, ambiguous near-tie, no face, multiple faces and low quality never select a student or create attendance. Unknown and ambiguous events can be logged as privacy-safe metadata (see below).
7. **Liveness / PAD:** the supplied `pad_model.onnx` is loaded through ONNX Runtime with SHA-256 and IO validation, but its provenance, preprocessing, class mapping and evaluation are unverified. The PAD adapter (`backend/app/services/anti_spoofing.py`) is fail-closed and reports `PAD_MODEL_UNAVAILABLE` when missing/broken or `PAD_UNVALIDATED` when configured but not approved. A liveness value of `LIVE` can only come from a *validated* PAD model, so **heuristics never authorize attendance**. Without a validated PAD, recognition is advisory and faculty confirm manually.
8. **Decision:** one eligibility function (`backend/app/services/attendance_eligibility.py`) validates genuine model, calibration artifact, quality `ACCEPTED`, status `recognized` above threshold, liveness exactly `LIVE`, session ownership/active status, roster and duplicate. Any failure returns an explicit reason code; manual/faculty confirmation remains the safe path.

### Unknown-face logging

Unknown and ambiguous detections can be recorded through `backend/app/services/unknown_face_service.py` when a recognition call is tied to a session. Records store **metadata only** — status, best score, threshold, quality/liveness labels, detector/model version, timestamp, and the sanitized camera source. They never store an image, crop, embedding or candidate student identity. Duplicates within `UNKNOWN_FACE_COOLDOWN_SECONDS` are coalesced, and records older than `UNKNOWN_FACE_RETENTION_DAYS` can be purged (`python -m app.cli purge-unknown-faces` or `DELETE /api/unknown-faces/purge`). See [PRIVACY.md](PRIVACY.md).

### Camera providers

`ml_engine/camera/provider.py` defines a provider interface for `webcam`, `esp32` (ESP32-CAM MJPEG/HTTP), `rtsp` (authorized CCTV) and `mock` (synthetic test). Sources are validated and credentials are stripped before logging. The backend exposes `GET /api/cameras/providers` and `POST /api/cameras/probe` to test connectivity without storing a frame. Real hardware is not available in this repository; adapters are exercised with the mock provider.

## Models and setup

Run `python scripts/download_models.py`. It downloads OpenCV Zoo YuNet 2023mar and SFace 2021dec assets, checks fixed SHA-256 hashes and smoke-loads with OpenCV CPU APIs. Review the upstream YuNet MIT model notice and SFace Apache-2.0 model license before intended use. Protect original notices. The service readiness route checks both files.

No ArcFace-trained private model is supplied. The bundled ONNX artifact is byte-identical to the FaceNox v1.0.0 FP32 release, and its inference preprocessing and class mapping are verified with exact parity tests. It has **no local evaluation and no deployment approval**, so it is never treated as a working anti-spoofing model and never returns `LIVE`. No embeddings, demographic analysis, emotion outputs, or fabricated test data are used. `MODEL_UNAVAILABLE` is a valid, visible non-match state.

## Reproducible evaluation (not run: no consented dataset)

Create identity-disjoint train/calibration/test partitions (never allow identity leakage). On the calibration partition, select quality gates and thresholds to meet an institution-defined FAR constraint, then freeze those settings. Evaluate once on the held-out test set. Report per-subgroup and aggregate precision/recall/F1 at a stated operating threshold, ROC/DET, FAR, FRR, unknown rejection, image quality strata, false-match review rate, CPU latency, throughput and memory. For presentation attacks, independently report APCER, BPCER and ACER by attack type/device/lighting. Include confidence intervals and the dataset license/provenance. Here, every one of these metrics is **not measured**; no numerical accuracy claim is made.


## Experimental liveness challenge-response prototype

`backend/app/services/liveness.py` adds a deliberately conservative temporal motion
helper. It checks nose-landmark movement over at least five ordered frames for a
requested left/right head-turn challenge. Its only positive result is
`CHALLENGE_RESPONSE_OBSERVED`, never `LIVE`.

This is **not integrated into attendance approval** and is not anti-spoofing:
replayed video, a moving print, camera mirroring, landmark jitter, and other
attacks can defeat or confuse simple motion checks. The existing API's
`INCONCLUSIVE` policy remains the safe production behaviour.

Before wiring it to a webcam:
1. Capture a short sequence (not a single JPEG) in the browser with explicit consent.
2. Generate a random challenge server-side and bind it to a short-lived session.
3. Extract YuNet landmarks for every frame; track one face consistently.
4. Normalize nose x-coordinate by face-box width and calibrate left/right mapping
   for mirrored and unmirrored camera streams.
5. Reject missing, multiple, inconsistent, out-of-order, or low-quality frames.
6. Expire and consume each challenge once; rate-limit attempts.
7. Keep the result as a review signal, not a standalone authorization decision.

For stronger protection, integrate a licensed, maintained PAD model (for example,
a MiniFASNet-family implementation with compatible weights) behind a provider
interface, then evaluate on consented bona fide and attack samples. Report APCER,
BPCER and ACER by attack instrument, camera and lighting. Do not claim accuracy
until held-out evaluation is complete.

## Integrated webcam challenge-response and passive PAD adapter (experimental)

The webcam workflow now has two API calls:

- `POST /api/sessions/{sid}/liveness/challenge` creates a random, user/session-bound, 90-second signed challenge (`LEFT` or `RIGHT`).
- `POST /api/sessions/{sid}/liveness/verify` accepts 5–20 chronologically captured JPEG/PNG/WebP frames and checks that one quality-passing face is present in every frame. It measures the normalized YuNet nose landmark displacement in the requested image direction.

A successful response is `CHALLENGE_RESPONSE_OBSERVED`, never `LIVE`. The server issues a short-lived, one-use, signed receipt. The subsequent webcam recognition request may attach that receipt; the resulting pending suggestion stores `CHALLENGE_RESPONSE_OBSERVED` as a signal. The approval endpoint still rejects ordinary `APPROVE` unless the liveness value is exactly `LIVE`; the only available completion path remains independent, reasoned faculty `MANUAL_VERIFY`. Motion challenge is replayable and is not proof of presence. Challenges/receipts are currently held in process memory: multi-worker or multi-instance deployment must move this state to Redis or a database with atomic consume semantics.

### Passive PAD ONNX adapter

`backend/app/services/anti_spoofing.py` is a fail-closed **ONNX Runtime** adapter using a strict sidecar manifest (model + `<model>.onnx.json`). The manifest is validated before any session is created:

```jsonc
{
  "schema_version": 1,
  "artifact": { "sha256": "<64-hex artifact checksum>" },
  "input":  { "name": "input",  "shape": [1, 3, 128, 128] },
  "output": { "name": "output", "shape": [1, 2], "kind": "logits" },
  "preprocessing": {
    "input_size": 128, "layout": "NCHW", "color": "RGB",
    "scale": 0.00392156862745098, "mean": [0, 0, 0], "std": [1, 1, 1],
    "resize_mode": "LETTERBOX", "interpolation": "AUTO", "border": "REFLECT101",
    "crop_expansion": 1.5, "crop_square": true,
    "verified": true
  },
  "class_mapping": { "real_class_index": 0, "fake_class_index": 1, "verified": true },
  "provenance": { "status": "VERIFIED" },
  "evaluation": { "accepted": false },
  "deployment": { "approved": false }
}
```

Behaviour:

- Missing model/manifest ⇒ `PAD_MODEL_UNAVAILABLE`.
- SHA-256 mismatch ⇒ refuse to load; no scoring.
- ORT must expose exactly one float input and one output with the declared names, dtypes and non-batch shapes.
- Scores are produced only when preprocessing/class mapping are verified **and** evaluation is accepted; even then they are `PAD_SCORE_UNVALIDATED` until deployment approval and a valid hash-bound `pad_validation.json`.
- `LIVE` additionally requires deployment approval and `PAD_VALIDATED=1`.
- Bad outputs (NaN/inf, wrong length, out-of-range/non-normalised probabilities, duplicate indices) become `PAD_INFERENCE_ERROR`, never a score.

The bundled manifest verifies provenance, preprocessing and class mapping but keeps `evaluation.accepted` and `deployment.approved` false, and no PAD validation artifact exists, so the shipped artifact produces no scores and never returns `LIVE`. See `docs/PAD_RECOVERY_INVESTIGATION.md`, `docs/PAD_MODEL_INSPECTION.md`, `docs/PAD_PREPROCESSING.md` and `docs/PAD_EVALUATION.md`.

### CCTV handling

The CCTV pipeline evaluates the passive PAD adapter on each quality-passing detected face at the selected checkpoints. PAD state is recorded in the checkpoint detail; the source video and extracted frames remain unretained. The CCTV workflow is passive: it cannot ask a person to perform a randomized action, and a few periodic stills cannot establish temporal liveness. CCTV suggestions therefore remain `INCONCLUSIVE` and require independent faculty verification regardless of PAD scores.

### Deployment and validation gates

- Configure a stable `APP_SECRET` of at least 32 bytes; challenge signatures inherit this application secret.
- For multiple API workers, replace process-local challenge/receipt dictionaries with Redis or persistent atomic one-use records and apply per-user/IP rate limits.
- Enforce HTTPS, consent/notice, purpose limitation, access controls, retention limits, and institution/legal review before classroom biometric use.
- Evaluate on consented, representative bona-fide and presentation-attack samples, split by identity and capture session. Include printed photos, phone/tablet replay, video replay, masks/other relevant attacks, varied cameras and classroom lighting.
- Report APCER, BPCER, ACER by attack instrument/device/lighting with confidence intervals. Do not set an automatic decision threshold or call scores accurate until held-out validation is complete.
- The current challenge is a weak usability/temporal signal. It can be passed by replayed video or manipulated imagery and can fail due to camera mirroring, head pose, face tracking jitter or landmark noise.
