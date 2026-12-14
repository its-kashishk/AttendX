# PAD Model Inspection — supplied `pad_model.onnx`

Status: **structurally inspected; provenance, preprocessing and class mapping VERIFIED;
not evaluated; not deployment-approved.** The artifact does **not** authorise automatic
attendance. The application reports `PAD_UNVALIDATED` and requires faculty confirmation.

Inspection date: 2026-12-13; provenance/parity update: 2026-12-14. Tools:
`scripts/inspect_pad_model.py` (ONNX Runtime 1.32.0, optional `onnx` 1.17 for
graph/checker details). Original supplied path: `C:\Users\Dell\Downloads\pad_model.onnx`
(left untouched). A byte-identical copy is in `ml_engine/checkpoints/pad_model.onnx`, with
sidecar `pad_model.onnx.json`.

## 1. Artifact identity

| Property | Value |
|---|---|
| Size | 1,912,594 bytes |
| SHA-256 | `af2381b88f38769222ed93379e12444e2a50814575de1c46170de570c55a42b6` |
| Upstream | FaceNox `v1.0.0` release asset `best_model.onnx` |
| Tag commit | `b3beb74c546b0bbf98bfe361c7ef0a94832509eb` |
| Licence | Apache-2.0 |
| ONNX IR version | 7 |
| Opset | `ai.onnx` 13 |
| Producer | `pytorch` 2.8.0 |
| Domain / model version | none / 0 |
| `doc_string` | none |
| `metadata_props` | none |
| External tensor data | none (all 152 initializers embedded, 1,873,752 bytes) |
| `onnx.checker` | PASS |
| Runtime | ONNX Runtime 1.32.0, `CPUExecutionProvider` |

The file itself still embeds no source URL, dataset, licence, author, class names or
preprocessing; all of that comes from the matching upstream release and tagged source. The
byte-identical comparison (release digest, independent download, local copy) is recorded in
[`docs/provenance/facenox_v1.0.0.json`](provenance/facenox_v1.0.0.json) and enforced by
`ml_engine/tests/test_pad_provenance.py`.

## 2. Graph / IO

```
input   : name="input"   type=tensor(float)  shape=[batch_size, 3, 128, 128]
output  : name="output"  type=tensor(float)  shape=[batch_size, 2]
```

- 120 nodes, 55 `Conv`, 33 `PRelu`, 12 `Add`, 3 `GlobalAveragePool`, 3 `Sigmoid`,
  3 `Mul`, 1 `BatchNormalization`, 2 `MatMul`.
- Depthwise-separable blocks named `/conv1`, `/conv2_dw`, `/conv_23`, `/conv_3`,
  `/conv_34`, `/conv_4`, `/conv_5`, `/conv_6_sep`, then `/linear`, `/bn`, `/logits`.
- Three squeeze-excitation (`se_module`) blocks.
- The structure matches the upstream MiniFASNet V2 SE architecture; byte identity to the
  published release is the actual provenance evidence, not the architecture alone.

## 3. Structural inference (not accuracy evidence)

Synthetic tensors were used only to prove the graph runs and to see raw output ranges.
They say nothing about spoof detection performance.

| Input | Raw output (index 0, index 1) | Softmax (index 0, index 1) |
|---|---|---|
| all zeros | `-1.910273, 1.909961` | `0.021452, 0.978548` |
| all ones | `-1.193761, 1.193425` | `0.084155, 0.915845` |
| uniform random, seed 7 | `1.374165, -1.372636` | `0.939732, 0.060268` |

Outputs are outside `[0, 1]`, so they are **raw logits**, not probabilities. The two values
are approximately negatives of each other, consistent with the upstream two-logit head.

## 4. Preprocessing — VERIFIED

Recovered from upstream **inference** code at the tag, not from training-data preparation:

- BGR → RGB frame conversion;
- YuNet detector box, 1.5× square expansion around the centre;
- frame clamping and `BORDER_REFLECT_101` padding;
- aspect-preserving letterbox to 128×128;
- `INTER_LANCZOS4` when enlarging, `INTER_AREA` otherwise;
- `float32 / 255`, no mean/std;
- HWC → CHW, dynamic batch.

Exact array equality with a vendored upstream reference is proven by
`ml_engine/tests/test_pad_upstream_parity.py`. Full specification:
[`PAD_PREPROCESSING.md`](PAD_PREPROCESSING.md).

## 5. Class mapping — VERIFIED

- Upstream `spoof_categories = [[0], [1, 2, 3, 7, 8, 9]]` maps label 0 (real) to class 0 and
  labels 1/2/3/7/8/9 (spoof) to class 1.
- Upstream inference reads `raw_logits[0]` as real and `raw_logits[1]` as spoof, classifying
  with `real_logit - spoof_logit >= threshold`.
- The head is `nn.Linear(128, 2, bias=False)`, exported without softmax.
- Upstream confusion matrix `[[31760, 789], [493, 38296]]` (97.58% real / 98.73% spoof) is
  consistent only with row 0 = real.

Manifest: `real_class_index=0`, `fake_class_index=1`, `output.kind="logits"`, both
`class_mapping.verified=true` and `preprocessing.verified=true`.

## 6. Integration status

`backend/app/services/anti_spoofing.py`:

1. Requires a sidecar manifest next to the model.
2. Verifies the SHA-256 of the artifact before creating an ONNX Runtime session.
3. Validates exactly one float input and one float output, their names, dtypes and
   static (non-batch) shapes against the manifest.
4. Requires a valid, hash-bound PAD validation artifact covering the exact model in
   addition to the manifest flags.
5. Produces no scores until evaluation is accepted.
6. Rejects NaN/infinity, wrong output length, out-of-range probabilities, non-normalised
   probability vectors and duplicate class indices.
7. Never returns `LIVE`. The policy layer requires `PAD_VALIDATED=1` plus evaluation and
   deployment approval.

Current status on this machine:

```
state=configured_unvalidated
validated=false
sha256_match=true
preprocessing_verified=true
class_mapping_verified=true
evaluation_accepted=false
deployment_approved=false
provenance_status=VERIFIED
pad_validation=PAD_VALIDATION_UNAVAILABLE
inspect_face -> PAD_MODEL_UNVALIDATED (scores not produced)
```

## 7. What would validate the model for deployment

Provenance, preprocessing and class mapping are now resolved. Still required:

1. **Independent evaluation** on consented, identity-disjoint data with print, screen
   replay and video replay attacks across lighting, distance and camera quality.
2. **Acceptance criteria**: APCER/BPCER/ACER (and per-attack breakdown) and ROC-AUC meeting
   a documented institutional threshold.
3. **A hash-bound evaluation report** and a hash-bound
   `backend/calibration/pad_validation.json`.
4. **Explicit institutional approval and authorization** with a non-expired window.
5. `PAD_VALIDATED=1` only after the above.

Until then PAD remains **UNVALIDATED** and automatic attendance stays disabled. This is
the correct fail-closed outcome, not a missing feature.

## 8. Reproduce

```powershell
# Structural report (JSON) — uses the copy in ml_engine/checkpoints
.\venv\Scripts\python.exe scripts\inspect_pad_model.py --json

# Raw output on synthetic tensors
.\venv\Scripts\python.exe scripts\inspect_pad_model.py --tensor random --seed 7

# Provenance and preprocessing parity
.\venv\Scripts\python.exe -m pytest ml_engine\tests\test_pad_provenance.py `
  ml_engine\tests\test_pad_upstream_parity.py -q
```

For IR/opset/checker details install `backend/requirements-dev.txt` (adds `onnx`).
