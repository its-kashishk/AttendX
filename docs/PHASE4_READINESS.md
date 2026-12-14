# Phase 4 Readiness — PAD provenance, parity and validation gate

Date: 2026-12-14. Status labels: **VERIFIED / IMPLEMENTED / PARTIALLY VERIFIED / BLOCKED /
NOT IMPLEMENTED**. Automated evidence: backend **115 passed, 2 skipped**; ML **54 passed,
1 skipped**; frontend `typecheck`, `lint` and production `build` pass; `compileall` passes.
The real `backend/attendance.db` was not modified or re-migrated in this phase. PAD remains
**unvalidated** and automatic attendance remains **disabled**.

## 1. Deliverable status

| # | Deliverable | Status | Evidence / note |
|---|---|---|---|
| 1 | Exact upstream artifact identification | **VERIFIED** | Release metadata digest, independent download and local copy all `af2381b8…42b6`, 1,912,594 bytes; `docs/provenance/facenox_v1.0.0.json`; `ml_engine/tests/test_pad_provenance.py` |
| 2 | Provenance record (repo/tag/commit/licence/assets) | **VERIFIED** | `docs/provenance/facenox_v1.0.0.json`; tag commit `b3beb74…`, Apache-2.0, three assets with full SHA-256 |
| 3 | Inference preprocessing recovered from inference code | **VERIFIED** | `src/inference/preprocess.py`, `demo.py`, `inference.py`, `src/config.py` at the tag; `docs/PAD_PREPROCESSING.md` |
| 4 | Upstream-faithful preprocessing implementation | **IMPLEMENTED + VERIFIED** | `LETTERBOX`, 1.5× square crop, reflect padding, LANCZOS4/AREA auto-selection, RGB, `/255`, CHW in `ml_engine/anti_spoofing/preprocess.py` |
| 5 | Exact array-equality parity tests | **VERIFIED** | Nine geometry cases, `np.array_equal`, vendored Apache-2.0 fixture; `ml_engine/tests/test_pad_upstream_parity.py` |
| 6 | Class mapping / output interpretation | **VERIFIED** | Class 0 = real, class 1 = spoof, raw logits; `spoof_categories`, `process_with_logits`, upstream confusion matrix; manifest + tests |
| 7 | Manifest reflects verified provenance/preprocessing/mapping | **IMPLEMENTED** | Flags true; `evaluation.accepted=false`, `deployment.approved=false` |
| 8 | Hash-bound PAD validation artifact validator | **IMPLEMENTED + VERIFIED** | `backend/app/services/pad_validation.py`; `backend/tests/test_pad_validation.py` |
| 9 | Evaluation framework (identity-disjoint, metrics, CIs) | **IMPLEMENTED + VERIFIED** | `ml_engine/anti_spoofing/evaluation.py`; `ml_engine/tests/test_pad_evaluation.py` |
| 10 | Evaluation CLI with consent/synthetic guards | **IMPLEMENTED + VERIFIED** | `scripts/evaluate_pad.py`; refuses overwrite, synthetic evidence and failed criteria |
| 11 | Real local PAD evaluation on consented data | **BLOCKED** | No consented, identity-disjoint presentation-attack dataset; no APCER/BPCER/ACER is claimed |
| 12 | Valid `pad_validation.json` | **NOT IMPLEMENTED (intentionally)** | Only an example template exists; creating one without evaluation would be fabrication |
| 13 | Deployment approval + `PAD_VALIDATED=1` | **BLOCKED** | Requires evaluation, approval and institutional authorization |
| 14 | Real ESP32-CAM/CCTV hardware validation | **BLOCKED** | Hardware not available |
| 15 | Automatic attendance enabled | **NOT IMPLEMENTED (intentionally)** | `automatic_attendance_enabled=false`; manual and faculty-approved CCTV paths unaffected |

## 2. Live state (unchanged fail-closed behaviour)

```
PAD state                  : configured_unvalidated
PAD validated              : false
artifact SHA-256 match     : true
provenance                 : VERIFIED
preprocessing verified     : true
class mapping verified     : true
evaluation accepted        : false
deployment approved        : false
PAD validation artifact    : PAD_VALIDATION_UNAVAILABLE
inspect_face()             : PAD_MODEL_UNVALIDATED (no scores)
liveness policy            : PAD_UNVALIDATED (never LIVE)
recognition calibration    : CALIBRATION_UNAVAILABLE
automatic attendance       : false
manual attendance          : available
faculty-approved CCTV      : available (scoped, audited)
```

A PAD failure can never be overridden by a high recognition score. `PAD_VALIDATED` must
remain unset.

## 3. The seven questions

1. **Is the supplied `pad_model.onnx` the exact FaceNox v1.0.0 release artifact?**
   **Yes, VERIFIED.** It is byte-identical to the FP32 `best_model.onnx` asset: SHA-256
   `af2381b88f38769222ed93379e12444e2a50814575de1c46170de570c55a42b6`, 1,912,594 bytes,
   matching the GitHub release digest and an independent download.

2. **What is the documented inference preprocessing?**
   **VERIFIED.** BGR→RGB; YuNet box; 1.5× square crop around the box centre; frame clamping
   and `BORDER_REFLECT_101`; aspect-preserving letterbox to 128×128; `INTER_LANCZOS4` when
   enlarging else `INTER_AREA`; centre reflect padding; `float32 / 255`; no mean/std;
   HWC→CHW; batch. AttendAI now implements this and proves exact array equality.

3. **What do the two outputs mean?**
   **VERIFIED.** Raw logits, no softmax. Index 0 = real (bona fide), index 1 = spoof.
   Classification is `real_logit − spoof_logit >= threshold`; the manifest records
   `real_class_index=0`, `fake_class_index=1`, `output.kind="logits"`.

4. **Was AttendAI's previous preprocessing equivalent?**
   **No.** It used a plain clamped crop and a direct stretch with `INTER_AREA`, with no 1.5×
   square expansion, reflect padding, letterbox or LANCZOS4. That is why a new verified
   path and parity tests were required; the old behaviour remains the default only for
   unrelated manifests.

5. **Has the model been evaluated locally?**
   **No.** No consented, identity-disjoint dataset exists here. APCER, BPCER, ACER,
   ROC-AUC and per-attack metrics are unmeasured. Upstream CelebA Spoof figures are the
   authors' numbers, not local evidence.

6. **Can automatic attendance be enabled now?**
   **No.** `evaluation.accepted=false`, `deployment.approved=false`, no
   `pad_validation.json`, and `PAD_VALIDATED` is unset. The correct state is
   `configured_unvalidated` with manual/faculty-approved attendance only.

7. **What is required next?**
   Collect a consented, identity-disjoint attack dataset on AttendAI cameras; run the
   verified preprocessing and `scripts/evaluate_pad.py`; meet institution-defined
   APCER/BPCER/ACER/ROC-AUC criteria; write and sign `pad_validation.json`; obtain named
   institutional approval and authorization with an expiry; only then set `PAD_VALIDATED=1`
   and re-run the full suite.

## 4. Safety invariants retained

- The original supplied model was not moved or modified.
- The real database, backups and model were not overwritten in this phase.
- No dataset was downloaded; no synthetic metric is presented as evidence.
- `PAD_UNVALIDATED`, `CALIBRATION_UNAVAILABLE`, `CALIBRATION_INVALID`,
  `PAD_VALIDATION_UNAVAILABLE` and `PAD_VALIDATION_INVALID` all fail closed.
- Manual attendance and faculty-approved CCTV review do not depend on PAD or calibration.
