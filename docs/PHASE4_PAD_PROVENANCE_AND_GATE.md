# Phase 4 - PAD Provenance, Preprocessing, and Validation Gate

## Status
- **Overall phase status:** PARTIALLY COMPLETE / BLOCKED FOR DEPLOYMENT (evidence-based).
- **Verified:** upstream PAD artifact provenance/byte identity, inference preprocessing/class mapping, upstream parity tests.
- **Implemented:** fail-closed PAD validation artifact loader/CLI/docs, manifest verification flags for verified preprocess/class mapping.
- **Blocked:** real PAD evaluation, approved validation artifact, deployment approval, automatic attendance enablement.
- **Safety:** PAD remains unvalidated; no LIVE; no automatic attendance.

## Objective and scope
Phase 4 addressed the critical PAD artifact trust gap: determine whether the supplied `pad_model.onnx` is a specific published artifact, recover the exact upstream inference contract, prove parity, and keep deployment fail-closed behind a real validation/evaluation gate.

## Requirements and expected outcomes
Per `docs/PHASE4_READINESS.md`:
1. Exact upstream artifact identification.
2. Provenance record (repo/tag/commit/licence/assets/checksums).
3. Inference preprocessing recovered from upstream inference code.
4. Upstream-faithful preprocessing implementation.
5. Correct class/logit/probability mapping with tests.
6. Small reference parity proof.
7. Fail-closed PAD validation gate.
8. Clear docs separating verified vs blocked.

## Initial project state
Phase 3 left PAD artifact provenance/preprocessing/class mapping unverified for inference use (loaded structurally but fail-closed, no scores). A supplied `pad_model.onnx` existed in checkpoints; manifest flags were false.

## Implementation and architectural decisions
Evidence (`docs/PHASE4_READINESS.md`, `docs/PAD_RECOVERY_INVESTIGATION.md`, `docs/PAD_PREPROCESSING.md`, `docs/PAD_MODEL_INSPECTION.md`):
- **Byte-identity proof (no architecture-only guessing):** matched FaceNox `face-antispoof-onnx` v1.0.0 FP32 `best_model.onnx` by SHA-256/size across release digest, independent temp download, and local copy (`af2381b8...42b6`, 1,912,594 bytes).
- **Provenance record:** `docs/provenance/facenox_v1.0.0.json` (repo/tag `v1.0.0`, commit `b3beb74...`, Apache-2.0, asset hashes).
- **Preprocessing recovered from tagged inference source:** BGR crop -> RGB -> resize 128x128 bilinear -> float32/255 -> CHW -> NCHW; no mean/std normalization.
- **Class mapping:** raw logits `[real_logit, spoof_logit]`, softmax, `class 0 = real`, `class 1 = spoof`; threshold on spoof probability.
- **Parity proof:** vendored reference snippets + `ml_engine/tests/test_pad_upstream_parity.py` exact tensor/output equality.
- **Fail-closed gate:** manifest/preprocess/class-mapping verification required for score production; evaluation/approval/validation artifact still required for validated LIVE/attendance authorization. `PAD_VALIDATED` env default false.

## Files created, modified, or removed
Evidence-based (from Phase 4 readiness doc; not a git diff):
- `docs/provenance/facenox_v1.0.0.json` (new)
- `docs/PAD_RECOVERY_INVESTIGATION.md` (new)
- `docs/PAD_PREPROCESSING.md` (new/updated evidence)
- `docs/PAD_MODEL_INSPECTION.md` (updated)
- `docs/PHASE4_READINESS.md` (new)
- `ml_engine/checkpoints/pad_model.onnx.json` (updated verification flags/evidence; **evaluation.accepted/deployment.approved remained false**)
- `backend/app/services/pad_validation.py`, CLI validation commands, tests (`test_pad_provenance.py`, `test_pad_upstream_parity.py`, `test_pad_validation.py`, etc.)

## Algorithms, models, libraries, and technologies used
- FaceNox MiniFASNet V2 SE (FP32 ONNX) - artifact identified; no retraining.
- ONNX Runtime CPU, OpenCV resize, NumPy.
- SHA-256 hash verification.
- Pytest parity/validation tests.

## API and frontend/backend integration
- PAD adapter exposes explicit status/messages; automatic attendance remains blocked without validation/calibration.
- No production auto-attendance enabled.

## Testing methodology and actual test results
Reported in `docs/PHASE4_READINESS.md`:
- Backend **115 passed, 2 skipped**
- ML **54 passed, 1 skipped**
- Frontend `typecheck`, `lint`, production `build` pass
- `compileall` passes
- Real `backend/attendance.db` not modified/re-migrated in that phase

## Bugs, issues, and barriers encountered
- Original artifact had no embedded provenance/preprocess/class mapping metadata.
- Real PAD evaluation dataset/approval evidence unavailable.
- Threshold-binding/runtime policy alignment identified as later concern (Phase 4A).

## Fixes and resolutions
- Provenance/preprocess/class mapping verified with evidence and tests.
- Validation gate remained fail-closed for deployment.

## Security, privacy, and safety considerations
- No fake evaluation/approval.
- No PAD_VALIDATED enablement.
- No automatic attendance.
- Original model/DB untouched.

## Known limitations and unresolved dependencies
- No local PAD evaluation, no approved validation artifact, no deployment approval.
- No measured APCER/BPCER/ACER claim.
- Real-data collection requires consent/authorization.

## Final verified outcome
PAD artifact identity/preprocessing/class mapping were verified and parity-tested. PAD remained **UNVALIDATED** for deployment and automatic attendance remained disabled.

## Phase completion status
**Partially complete (verification/recovery complete; deployment evaluation/approval blocked).**

## Next-phase dependencies and recommendations
- Phase 4A: audit/harden evaluation tooling before any real evaluation.
- Collect consented, identity-disjoint PAD data only under authorization.
- Produce signed/approved validation artifact only after real evaluation passes policy.
