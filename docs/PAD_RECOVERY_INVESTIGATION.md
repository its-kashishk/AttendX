# PAD Recovery Investigation — supplied `pad_model.onnx`

Date: 2026-12-14. Scope: establish, without guessing, whether the supplied
`pad_model.onnx` is a specific published artifact, and if so recover its documented
inference pipeline, class mapping and evaluation status. This is an evidence record, not
an approval. **PAD remains unvalidated and automatic attendance remains disabled.**

## 1. Question and starting point

The file was supplied only as `C:\Users\Dell\Downloads\pad_model.onnx`. Nothing embedded
in it names an author, repository, dataset, licence, class order or preprocessing. The
Phase 3 investigation therefore treated it as an untrusted artifact and kept every
manifest verification/approval flag false.

The recovery question was: *is this exact file a published release asset, and what does
the author's own inference code say about how to run it?*

## 2. Method (no inference from architecture alone)

1. Search for a public project whose release artifacts match the observed architecture
   family (mini-FASNet-style depthwise CNN with three SE blocks, two-logit head).
2. Record the candidate repository, tag, commit, release metadata and licence.
3. Download the candidate release asset to a temporary directory only.
4. Hash the release asset, an independent download and the AttendAI copy with SHA-256 and
   compare exact sizes. **Byte identity**, not architectural similarity, is the evidence.
5. Fetch the **inference** source at the exact tag (not training-data preparation) and
   recover preprocessing, output interpretation and class order.
6. Prove parity with vendored reference code and array-equality tests.
7. Leave evaluation and deployment approval as separate, human gates.

No dataset was downloaded. No model file was modified. The original supplied file was not
moved or overwritten.

## 3. Repository and release evidence

| Item | Value |
|---|---|
| Repository | `https://github.com/facenox/face-antispoof-onnx` |
| Licence | Apache-2.0 |
| Default branch | `main` |
| Tag | `v1.0.0` |
| Tag commit | `b3beb74c546b0bbf98bfe361c7ef0a94832509eb` |
| `main` commit at verification | `2f8dd93dd0fd9d120f08e83d9020719f67ffdb68` |
| Release id | `273957939` |
| Release name | `MiniFASNet V2 SE (98.20% Acc)` |
| Published | `2026-01-03T15:30:23Z` |
| Release metadata | `https://api.github.com/repos/facenox/face-antispoof-onnx/releases/tags/v1.0.0` |

Release assets (full SHA-256 digests from the GitHub release metadata):

| Asset | Bytes | SHA-256 | Used by AttendAI |
|---|---:|---|---|
| `best_model.onnx` (FP32) | 1,912,594 | `af2381b88f38769222ed93379e12444e2a50814575de1c46170de570c55a42b6` | **yes** |
| `best_model.pth` | 2,965,272 | `290ad61b0ece12a4afef5186076415b05ef07f19d9e103db89875af05e795c02` | no |
| `best_model_quantized.onnx` (INT8) | 626,197 | `fde20585635cae62ed1d41796f76b6f8bc4b92cd91ec1cf0f1bc6485d2d587a9` | no |

The repository advertises a “600 KB” model; that is the **INT8 quantized** asset. The FP32
asset used here is 1.82 MB / 1,912,594 bytes. Upstream `demo.py` defaults to the quantized
file, so the provenance comparison was deliberately pinned to `best_model.onnx`.

## 4. Byte-identity result

| Comparison | SHA-256 | Bytes |
|---|---|---|
| GitHub release digest | `af2381b8…42b6` | 1,912,594 |
| Independent download to temp | `af2381b8…42b6` | 1,912,594 |
| AttendAI `ml_engine/checkpoints/pad_model.onnx` | `af2381b8…42b6` | 1,912,594 |

`hash_equal = true`, `size_equal = true`. The installed file is the exact v1.0.0 FP32
release asset. The evidence is recorded machine-readably in
[`docs/provenance/facenox_v1.0.0.json`](provenance/facenox_v1.0.0.json) and checked by
`ml_engine/tests/test_pad_provenance.py`.

## 5. Recovered inference pipeline (from tagged source, not guessed)

Source files at `b3beb74…`:

- `demo.py`
- `src/inference/preprocess.py`
- `src/inference/inference.py`
- `src/config.py`

Recovered pipeline:

1. OpenCV frame is BGR; upstream converts to **RGB** before detection/crop.
2. Detector: `cv2.FaceDetectorYN` (YuNet), 320×320 input, confidence 0.8, NMS 0.3,
   `min_face_size=60`, `margin=5`. The YuNet box `(x, y, w, h)` is converted to
   `(x1, y1, x2, y2)`.
3. `bbox_expansion_factor = 1.5`. A square crop of side
   `int(max(w, h) * 1.5)` is centred on the box; coordinates are clamped to the frame and
   missing edges are padded with `cv2.BORDER_REFLECT_101`. The crop must be exactly square.
4. Letterbox to 128×128 preserving aspect ratio:
   `ratio = 128 / max(old_h, old_w)`, `scaled = int(old * ratio)` per side,
   `INTER_LANCZOS4` when `ratio > 1.0` (upscaling) else `INTER_AREA`; remaining edges are
   centre-padded with `BORDER_REFLECT_101`.
5. `float32`, divide by `255.0`, **no mean/std subtraction**.
6. HWC→CHW, batch shape `(N, 3, 128, 128)`.

## 6. Recovered output and class mapping

- `src/config.py` defines `spoof_categories = [[0], [1, 2, 3, 7, 8, 9]]`.
  `transform_spoof_type` maps label `0` to class `0` and labels `1/2/3/7/8/9` to class `1`.
- `src/inference/inference.py` treats `raw_logits[0]` as **real** and `raw_logits[1]` as
  **spoof**, classifying with `real_logit - spoof_logit >= threshold`.
- The PyTorch head is `nn.Linear(embedding_size, 2, bias=False)` named `logits`; the ONNX
  export uses the model directly, with **no softmax**. Output kind is therefore raw logits.
- The upstream confusion matrix `[[31760, 789], [493, 38296]]` implies 97.58% real and
  98.73% spoof accuracy only if row 0 is real, which agrees with the mapping above.

Class mapping is recorded as **VERIFIED** in the manifest and re-checked by
`backend/tests/test_pad_validation.py` and the parity/interpretation tests.

## 7. Important finding: the old AttendAI preprocessing was not equivalent

Before this recovery, AttendAI's `crop_face()` used a plain clamped detector crop and
`to_tensor()` stretched it directly to 128×128 with `INTER_AREA` everywhere. Colour order,
scale/mean/std and CHW layout happened to match, but the crop geometry and resampling did
not:

- no 1.5× square expansion around the box centre;
- no reflect padding;
- no aspect-preserving letterbox;
- no `INTER_LANCZOS4` for upscaling.

Using the old path would have silently changed the task the network sees. A new
`LETTERBOX`/`crop_square`/`crop_expansion` path was added to
`ml_engine/anti_spoofing/preprocess.py`, with the legacy stretch behaviour kept as the
default for unrelated manifests.

## 8. Parity proof

`ml_engine/tests/fixtures/facenox_v1_0_0_preprocess.py` is a verbatim Apache-2.0 reference
copy of the upstream `src/inference/preprocess.py` from tag `v1.0.0` (commit
`b3beb74…`). It is test-only and never imported by production code.

`ml_engine/tests/test_pad_upstream_parity.py` compares AttendAI's implementation with that
reference across nine crop/geometry cases (downscale, upscale, negative padding, frame
edges, tiny boxes, very small faces) and asserts **exact `np.array_equal`**, not a loose
tolerance. It also checks the manifest's verified preprocessing equals the upstream
parameters.

## 9. What is still missing

Recovering provenance, preprocessing and class mapping does **not** validate the model for
this deployment. Still outstanding:

- a consented, identity-disjoint presentation-attack evaluation on AttendAI cameras and
  conditions;
- measured APCER/BPCER/ACER, per-attack APCER, ROC-AUC and confidence intervals;
- a hashed evaluation report and a hash-bound PAD validation artifact;
- named institutional approval and authorization with an expiry.

Consequently the manifest keeps `evaluation.accepted=false`,
`deployment.approved=false`, and the adapter keeps producing no scores
(`PAD_MODEL_UNVALIDATED`). See [`PAD_EVALUATION.md`](PAD_EVALUATION.md) and
[`PHASE4_READINESS.md`](PHASE4_READINESS.md).

## 10. Reproduce

```powershell
# Byte identity and release record
.\venv\Scripts\python.exe -m pytest ml_engine\tests\test_pad_provenance.py -q

# Preprocessing parity (exact array equality)
.\venv\Scripts\python.exe -m pytest ml_engine\tests\test_pad_upstream_parity.py -q

# Structural inspection
.\venv\Scripts\python.exe scripts\inspect_pad_model.py --json
```
