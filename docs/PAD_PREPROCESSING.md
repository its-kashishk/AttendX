# PAD Preprocessing Specification

Status: **VERIFIED** against FaceNox v1.0.0 **inference** source at commit
`b3beb74c546b0bbf98bfe361c7ef0a94832509eb`, with exact array-equality tests. This does
**not** approve the model: evaluation and deployment approval remain outstanding, so
PAD stays `PAD_UNVALIDATED` and automatic attendance stays disabled.

See [`PAD_RECOVERY_INVESTIGATION.md`](PAD_RECOVERY_INVESTIGATION.md) for how the
provenance was established.

## 1. Installed artifact

| Item | Value |
|---|---|
| File | `ml_engine/checkpoints/pad_model.onnx` |
| Source | FaceNox `v1.0.0` release asset `best_model.onnx` |
| Bytes | 1,912,594 |
| SHA-256 | `af2381b88f38769222ed93379e12444e2a50814575de1c46170de570c55a42b6` |
| Input | `input`, `tensor(float)`, `[batch, 3, 128, 128]` |
| Output | `output`, `tensor(float)`, `[batch, 2]`, raw logits |
| Runtime | ONNX Runtime CPU |

## 2. Exact inference pipeline (upstream v1.0.0)

| Step | Operation | Notes |
|---|---|---|
| 1 | Frame is BGR in OpenCV; convert to **RGB** | Upstream converts before crop |
| 2 | Detect with YuNet (`cv2.FaceDetectorYN`) | 320×320, conf 0.8, NMS 0.3, min face 60, margin 5 |
| 3 | Convert detector box `(x, y, w, h)` to `(x1, y1, x2, y2)` | Upstream `demo.py` does this |
| 4 | Square crop | side `int(max(w, h) × 1.5)`, centred; clamp to frame |
| 5 | Reflect padding | `cv2.BORDER_REFLECT_101`; result must be exactly square |
| 6 | Letterbox to 128×128 | preserve aspect: `ratio = 128 / max(h, w)` |
| 7 | Resize interpolation | `INTER_LANCZOS4` if `ratio > 1.0`, else `INTER_AREA` |
| 8 | Centre-pad remainder | `BORDER_REFLECT_101`, `top = dh // 2`, `left = dw // 2` |
| 9 | Scale | `float32 / 255.0` |
| 10 | Normalisation | **none** — mean `[0,0,0]`, std `[1,1,1]` |
| 11 | Layout | HWC → CHW; batch `(1, 3, 128, 128)` |

No centre-crop, no landmark alignment, no ImageNet mean/std, no BGR input. The recognition
pipeline's 112×112 five-landmark SFace crop must **not** be reused for PAD.

## 3. Manifest specification

`ml_engine/checkpoints/pad_model.onnx.json` now records:

```json
"preprocessing": {
  "input_size": 128,
  "layout": "NCHW",
  "color": "RGB",
  "scale": 0.00392156862745098,
  "mean": [0.0, 0.0, 0.0],
  "std": [1.0, 1.0, 1.0],
  "resize_mode": "LETTERBOX",
  "interpolation": "AUTO",
  "border": "REFLECT101",
  "crop_expansion": 1.5,
  "crop_square": true,
  "verified": true
}
```

`verified=true` means “matches the upstream inference source and parity tests”, not
“model approved”.

## 4. Implementation

`ml_engine/anti_spoofing/preprocess.py` is the single implementation used by the backend
adapter and offline tools.

- `crop_face(frame, box, spec)`:
  - legacy/default spec (`crop_expansion=1.0`, `crop_square=false`) keeps the old clamped
    detector crop for unrelated manifests;
  - FaceNox spec performs the 1.5× square expansion, frame clamping and
    `BORDER_REFLECT_101` padding. Box format is `(x, y, w, h)`; upstream's
    `(x1, y1, x2, y2)` is converted in the parity test, not in production.
- `to_tensor(crop, spec)`:
  - `STRETCH` (default) or `LETTERBOX` resize;
  - `AUTO` interpolation means LANCZOS4 while enlarging in letterbox mode, otherwise
    `INTER_AREA`;
  - channel order is fixed **before** per-channel mean/std are applied;
  - when `scale == 1/255` it divides by 255 to match the upstream float32 arithmetic
    exactly; other scales multiply;
  - rejects empty crops and non-finite tensors.

The spec is rejected if `verified` is not true, `input_size` is outside 16–512, layout or
colour is unknown, scale is non-positive/non-finite, `mean`/`std` are not three finite
numbers, `std` contains zero, or a letterbox spec has no border mode.

## 5. Parity evidence

- `ml_engine/tests/fixtures/facenox_v1_0_0_preprocess.py` — vendored Apache-2.0 reference
  of upstream `src/inference/preprocess.py` at `v1.0.0`. Test-only.
- `ml_engine/tests/test_pad_upstream_parity.py` — nine geometry cases; asserts
  `np.array_equal` on the full `(1, 3, 128, 128)` tensor, plus manifest-parameter checks
  and RGB channel-order checks.
- `ml_engine/tests/test_pad_provenance.py` — local SHA-256/size against the release record.
- `backend/tests/test_pad_validation.py` — a validation artifact must carry the same
  verified preprocessing spec as the active manifest.

Run:

```powershell
.\venv\Scripts\python.exe -m pytest ml_engine\tests\test_pad_upstream_parity.py `
  ml_engine\tests\test_pad_provenance.py -q
```

## 6. Activation rules after parity

A verified preprocessing spec is necessary but not sufficient. Inference output is still
withheld until:

1. `artifact.sha256` matches the file;
2. ORT IO matches the manifest;
3. `preprocessing.verified=true` and the spec is valid;
4. `class_mapping.verified=true` with distinct indices in range;
5. `evaluation.accepted=true` with a pinned report;
6. a valid, hash-bound `backend/calibration/pad_validation.json`;
7. `deployment.approved=true` and `PAD_VALIDATED=1`.

Current state: 1–4 pass; 5–7 do not. Therefore `inspect_face()` returns
`PAD_MODEL_UNVALIDATED` without producing scores, and the liveness policy returns
`PAD_UNVALIDATED`.

## 7. Offline inspection only

`scripts/inspect_pad_model.py --image ...` can display raw numbers with an explicit
preprocessing. It is an inspection tool, not an evaluation, and never emits `LIVE`.
