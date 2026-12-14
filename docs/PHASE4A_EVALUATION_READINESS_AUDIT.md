# Phase 4A — PAD Evaluation Readiness Audit

Date: 2026-12-14
Scope: the existing presentation-attack-detection (PAD) evaluation path, from dataset
manifest to scores, threshold, metrics, report and validation artifact.
Status: **AUDIT COMPLETE — REAL EVALUATION STILL BLOCKED.**

This audit did **not** collect evaluation data, set `PAD_VALIDATED=1`, create
`backend/calibration/pad_validation.json`, approve deployment, change the live PAD
threshold, alter the ONNX model, or modify the real attendance database. Automatic
attendance remains disabled. Manual attendance and faculty-approved CCTV paths are
unchanged.

## 1. Verdict

The evaluation framework is materially stronger than at the start of Phase 4A, but it is
not ready to produce deployment evidence. The blocking gap is **evidence**, not tooling:
there is no consented, identity-disjoint PAD dataset, no institutional acceptance policy,
no named approver, no authorization reference, no signing key and no real evaluation run.

A second blocking engineering gap remains: the live liveness policy uses the configuration
defaults `PAD_REAL_THRESHOLD=0.80` / `PAD_FAKE_THRESHOLD=0.20`, not the threshold selected
by the evaluator. Because automatic attendance is disabled this cannot currently admit
anyone, but the evaluated threshold must be wired to the decision policy before any
deployment approval.

## 2. Status table

| Area | Status | Evidence / limitation |
|---|---|---|
| Model provenance and SHA-256 | **VERIFIED** | Release asset and local copies all hash `af2381b8…42b6`, size 1,912,594; `docs/provenance/facenox_v1.0.0.json`, `ml_engine/tests/test_pad_provenance.py` |
| Preprocessing parity | **VERIFIED** | Exact array-equality parity against vendored upstream reference; `ml_engine/tests/test_pad_upstream_parity.py` |
| Class mapping / spoof direction | **VERIFIED** | Class 0 real, class 1 spoof; raw logits; `logits[0]=real`, `logits[1]=spoof`; previously verified against upstream inference and confusion matrix |
| Dataset manifest schema and consent flags | **IMPLEMENTED** | Strict loader; malformed manifests, unsupported labels/splits, missing attack types and absent consent are rejected |
| Non-synthetic media inventory | **IMPLEMENTED** | Relative `media.root`, one file per sample, readable image check, per-file SHA-256, duplicate path/content rejection, mandatory pinned inventory hash |
| Dataset path confinement / no remote URLs | **IMPLEMENTED** | Absolute paths, URLs and path traversal outside the manifest directory are rejected; verified by regression tests |
| Identity-disjoint enforcement | **PARTIALLY VERIFIED** | Code rejects a `subject_id` appearing in both calibration and test, and rejects byte-identical images. It does **not** biometrically verify subject labels, detect near-duplicate frames, or prove exclusion from the upstream training set |
| APCER/BPCER/ACER/confusion math | **VERIFIED** | Known-value tests cover zero-error, all-attacks-accepted, BPCER, ACER and confusion counts; spoof-score direction is explicit |
| ROC-AUC | **VERIFIED** | Rank-based, attack positive, average ranks for ties; all-one-class returns `None`, never zero |
| Per-attack APCER | **IMPLEMENTED** | Per-category counts, APCER and Wilson interval; every category is checked against `max_per_attack_apcer` |
| Confidence intervals | **PARTIALLY VERIFIED** | Wilson for binomial rates; subject-level cluster bootstrap for ACER with fixed seed and recorded resamples. Small samples are honest but unstable; no hierarchical model |
| Calibration-only threshold selection | **VERIFIED** | Threshold chosen on calibration split only; regression test proves changed test scores cannot change it |
| Impossible BPCER target | **IMPLEMENTED** | Fallback is anchored at the highest **attack** score, records `target_met=false`, and cannot accept every attack; regression test covers a high bona-fide score |
| Threshold bound to live decision policy | **NOT IMPLEMENTED** | `liveness.py` still uses configured 0.80/0.20 thresholds; this is a deployment blocker, not a live risk while automatic attendance is off |
| Criteria validation and acceptance checks | **IMPLEMENTED** | Criteria require a version, all metric ceilings, a per-attack ceiling and minimum identity/bona fide/attack/attack-type counts; missing criteria can never pass |
| Overall metrics masking a weak attack | **IMPLEMENTED** | Acceptance includes every per-attack APCER; validator rejects a failing category |
| Reproducibility evidence | **PARTIALLY VERIFIED** | Report records model hash/size, preprocessing and class fingerprints, dataset and media inventory hashes, scores hash, software versions, metric/CI definitions, threshold, criteria version and timestamp. No real run exists yet |
| Evidence invalidation | **IMPLEMENTED** | Validation artifact binds model, preprocessing, class mapping, dataset, scores, report, threshold and criteria version; any mismatch invalidates |
| Validation artifact fail-closed behavior | **VERIFIED** | Missing/expired/altered/failed-criteria/unsigned artifacts are rejected; example template rejected with explicit reasons |
| Mandatory artifact signature | **IMPLEMENTED** | `PAD_VALIDATION_SIGNING_KEY` and a matching HMAC are required; a missing key or signature is rejected |
| No JSON-only enablement | **VERIFIED** | Manifest approval flags alone cannot set `validated=true`; a valid hash-bound artifact is also required |
| Security/privacy of evaluation inputs | **IMPLEMENTED** | No remote image fetch, path confinement, no raw faces in reports, hashes instead of biometric payloads; consent fields mandatory |
| Consent/retention/ethics requirements | **BLOCKED** | Institutional policy and consented dataset do not exist |
| Real held-out evaluation | **BLOCKED** | No consented, identity-disjoint dataset or scores |
| Institutional acceptance criteria | **BLOCKED** | Only labelled example values exist; none is approved |
| Named approver / authorization / expiry | **BLOCKED** | Not supplied |
| Automatic attendance | **DISABLED (INTENTIONAL)** | `PAD_VALIDATED` unset; no artifact; `validated=false`; `PAD_MODEL_UNVALIDATED` |
| Manual attendance / approved CCTV | **UNCHANGED** | Independent of PAD and calibration |

Live status observed after this audit:

```text
PAD_VALIDATED = None
pad_validation.json exists = False
state = configured_unvalidated
validated = False
evaluation_accepted = False
deployment_approved = False
provenance_status = VERIFIED
validation reason = PAD_VALIDATION_UNAVAILABLE
inspect_face = PAD_MODEL_UNVALIDATED
```

## 3. What this audit changed

### 3.0 Continuation (this run)
- Tests were run first (no code changes before results): `venv\Scripts\python.exe -m pytest backend/tests ml_engine/tests -q` => **186 passed, 3 skipped, 609 warnings in 47.15s** (0 failures, 0 errors; existing deprecation warnings only).
- Identity/leakage hardening: evaluator now requires stable non-empty `subject_id` (already enforced) and records `training_identity_disjoint` as `VERIFIED_DISJOINT` only when `dataset.training_subject_ids` is declared and disjoint; otherwise it is explicitly `UNVERIFIED` (never silently verified). Declared training overlap is rejected.
- Diagnostic near-duplicate screening added (local OpenCV `dhash` over decoded media; exact SHA-256 duplicates remain hard-rejected). Screening is diagnostic only, not identity proof; no images uploaded/sent externally; method/limitations recorded in report (`duplicate_screening`).
- Report now records `dataset.training_identity_disjoint`, `identity_disjoint.training_identity_disjoint`, and `threshold.runtime_threshold_binding="UNVERIFIED"` with an explicit note that runtime `liveness.py` still uses configured `PAD_REAL_THRESHOLD`/`PAD_FAKE_THRESHOLD` (not the evaluated spoof-score threshold).
- Validator regression tests added for missing named approver, missing authorization reference, class-mapping fingerprint mismatch, threshold method mismatch, threshold direction mismatch, and `target_met=false`.
- No runtime threshold translation was applied (unsafe/speculative). Runtime remains fail-closed/unvalidated.



Only verified defects and genuine evidence gaps were changed. No model file, database,
live threshold, approval flag or deployment setting was altered.

### 3.1 Dataset integrity

- A non-synthetic manifest now requires `media.root` and one relative `file` per sample.
- `media.root` and each sample path must resolve inside the manifest directory; URLs and
  absolute paths are rejected.
- Every file must exist, decode as an image, and be unique by relative path and by
  SHA-256 content. Exact duplicate images are rejected even when filenames and subject IDs
  differ.
- `dataset.media_manifest_sha256` is mandatory and must equal the canonical
  `{sample_id: file_sha256}` inventory the evaluator recomputes.
- Invalid samples are never silently dropped; malformed input aborts with an explicit
  error.
- Synthetic datasets remain supported for framework self-tests, are flagged in the report,
  and cannot become deployment evidence.

### 3.2 Metrics and thresholds

- Added finite-score validation so non-finite values cannot enter a rate.
- Made subgroup omissions explicit: a subgroup lacking both labels is reported as
  unevaluated instead of being silently skipped.
- Added the excluded-sample count to split counts.
- Fixed the unachievable-BPCER fallback: it now uses the highest **attack** score. Using the
  highest overall score could accept every attack when that score belonged to a bona-fide
  sample.
- Recorded the threshold as a spoof-score threshold with an explicit direction:
  reject when `spoof_score >= threshold`.

### 3.3 Criteria and acceptance

- `normalize_criteria()` now validates a complete, versioned policy:
  `version`, `max_apcer`, `max_bpcer`, `max_acer`, `min_roc_auc`,
  `max_per_attack_apcer`, `min_identities`, `min_bona_fide`, `min_attack`,
  `min_attack_types`.
- `evaluate()` writes an explicit acceptance object. With no criteria the object records
  `passed=false` and `reason`; it cannot auto-pass.
- Acceptance checks include every per-attack APCER and the minimum evidence counts, so a
  weak attack category cannot be hidden by a good overall ACER.
- The CLI accepts `--criteria <file>`; without it, clearly labelled
  `example-unapproved` defaults are used only for self-tests.

### 3.4 Reproducibility evidence

The report now records:

- model filename, SHA-256 and size;
- verified preprocessing specification and its canonical fingerprint;
- class-mapping fingerprint and output kind;
- dataset name, provenance, licence, consent and identity-disjoint assertions;
- manifest SHA-256, media inventory SHA-256 and recomputed content inventory SHA-256;
- scores SHA-256 and error policy;
- calibration/test counts, identities, attack types, inference errors, fail-closed and
  excluded counts;
- threshold method, value, target, target-met flag and direction;
- metric definitions and CI methods;
- Python, platform, NumPy and OpenCV versions;
- criteria version and acceptance checks;
- generated timestamp.

The CLI also refuses a model sidecar whose pinned artifact hash/size does not match the
actual model, so preprocessing evidence cannot be borrowed from a different artifact.
`write_report()` now writes atomically, so a failed write cannot leave a half-written
pinned report.

### 3.5 Validation artifact

The artifact validator now additionally requires:

- a `criteria.version` and all minimum-count fields;
- every per-attack APCER to meet `criteria.max_per_attack_apcer`;
- artifact/evaluation counts to agree;
- report `acceptance.passed=true` and a matching criteria version;
- report software versions, metric definitions and CI methods;
- matching preprocessing and class-mapping fingerprints between report, artifact and the
  active manifest;
- `fail_closed` error policy;
- a met BPCER target when `target_bpcer` was used;
- report per-attack values to match the artifact;
- `PAD_VALIDATION_SIGNING_KEY` and a matching HMAC signature.

The example template remains invalid and now records null `version` and zero minimums.

## 4. Residual blockers and honest limitations

1. **No dataset.** There is no consented, identity-disjoint PAD dataset in the repository
   or in this environment. Nothing below can be measured until one exists.
2. **Identity labels are declared, not biometric.** The evaluator can prove that manifest
   `subject_id` values do not cross splits and that exact files are not duplicated. It
   cannot prove that two differently named subjects are different people, that frames from
   one video were not split across splits, or that upstream training identities were
   excluded.
3. **Upstream training overlap is unknown.** The model was trained upstream on CelebA Spoof
   according to its authors. Local test identities cannot be checked against that training
   set.
4. **Threshold not wired to liveness.** The evaluator can select and record a threshold, but
   `ml_engine/anti_spoofing/liveness.py` still applies `PAD_REAL_THRESHOLD` and
   `PAD_FAKE_THRESHOLD`. This must be fixed and re-tested before deployment.
5. **No institutional policy.** Example ceilings are not approval. Minimum counts, attack
   taxonomy, subgroup ceilings, latency budget, approver, authorization reference and
   validity period are undecided.
6. **Signature key custody is undefined.** The validator now requires a signing key, but key
   generation, custody, rotation and separation of duties are institutional decisions.
7. **Bootstrap CI is not a full hierarchical model.** It resamples subjects, which is
   appropriate for identity-clustered data, but with few subjects the interval is wide and
   unstable. The report states the resample count and seed; it does not pretend precision.
8. **`exclude` error policy is intentionally not approvable.** It is useful for diagnosis
   only. Final evidence must use `fail_closed`, which is conservative for both labels.

## 5. Dataset collection specification

This is the minimum specification for data that could support a real Phase 4A evaluation.
It is a specification, not a collected dataset.

### 5.1 Governance before capture

- Written institutional approval for the evaluation purpose, scope and duration.
- Consent from every participant covering capture, storage, evaluation and retention.
- A retention and deletion schedule, access-control list and incident procedure.
- A pseudonymous subject ID scheme. Never put names, roll numbers, email addresses or raw
  face images in reports.
- A documented statement that participation is voluntary and can be withdrawn.

### 5.2 Split design

- Assign each subject to exactly one split **before** capture: `calibration` or `test`.
- No subject may appear in both splits. This is checked by code.
- Keep a reserve pool for replacing withdrawn subjects without moving anyone across splits.
- Never tune preprocessing, thresholds, criteria or attack taxonomy on the test split.
- Suggested starting scale (institution must set the real numbers): at least 30 identities,
  at least 300 bona-fide samples and at least 150 attack samples in the held-out test split,
  with at least two attack types. More identities matter more than more frames per identity.

### 5.3 Bona-fide capture

Capture variation that the attendance deployment will actually see:

- lighting: daylight, indoor, low light, backlight;
- distance: near, normal, far;
- device: laptop webcam, phone front camera, CCTV/ESP32 where in scope;
- accessories and appearance: glasses, mask if in scope, head covering, beard/makeup
  changes where relevant;
- motion and pose: frontal, slight yaw/pitch, natural blink/expression.

Record `lighting`, `device`, `distance` in `condition` for subgroup reporting.

### 5.4 Attack capture

At minimum, if in scope:

- printed photograph: A4 and phone-sized, glossy and matte;
- static image replay on a phone/tablet screen;
- video replay on a phone/tablet/laptop screen;
- optional 3D mask only if the institution explicitly includes it.

Record a stable `attack_type` string per category. Do not use vague labels such as
`"other"` unless the institution defines them. Every attack sample must have a type.

### 5.5 Files and manifest

- Store images under a relative `media/` directory beside the manifest.
- One image file per sample. Do not reuse a file for two samples.
- Use PNG or JPEG; every file must decode with OpenCV.
- Compute each file's SHA-256 and the canonical inventory hash:

  ```text
  inventory = {sample_id: file_sha256, ...}
  media_manifest_sha256 = sha256(canonical_json(inventory))
  ```

  Canonical JSON is sorted keys with `,` and `:` separators and no extra whitespace.
- The evaluator recomputes the inventory and rejects a mismatch.
- Keep `sample_id` unique and stable. Keep `subject_id` pseudonymous and stable within a
  split.
- A sample record must contain `sample_id`, `subject_id`, `split`, `label`, `file`, and
  `attack_type` when `label="attack"`. `condition` is optional but recommended.

### 5.6 Scores

- Run the exact frozen `pad_model.onnx` through the verified preprocessing pipeline.
- Emit one score per sample: `{"sample_id": "...", "score": <spoof probability>}`.
- On failure, emit `{"sample_id": "...", "error": "<short reason>"}`. Do not invent a score.
- Use `error_policy=fail_closed` for final evidence.
- Keep the scores file with the manifest and report; its SHA-256 is pinned.

### 5.7 Evidence pack

- dataset manifest and media inventory;
- scores file;
- evaluation report with SHA-256;
- approved criteria file with a version;
- validation artifact bound to all of the above, HMAC-signed;
- named approver, authorization reference and expiry;
- a short memo recording the exact commands, software versions and any exclusions.

## 6. Institutional decisions required before real evaluation

The institution must decide and record each item. The framework must not invent them.

1. **Acceptance thresholds:** maximum APCER, BPCER, ACER; minimum ROC-AUC; maximum
   per-attack APCER; any subgroup ceilings.
2. **Minimum evidence:** minimum identities, bona-fide samples, attack samples and attack
   types in the held-out test split.
3. **Attack taxonomy:** which print, replay, mask or other attacks are in scope and how
   they are named.
4. **Bona-fide conditions:** required lighting, distance, device and accessory coverage.
5. **Subgroup policy:** what counts as an unacceptable subgroup gap and how it is handled.
6. **Latency and availability:** p95 decision latency and failure behavior within the
   attendance interaction budget.
7. **Consent, ethics and retention:** who may collect, how long data is kept, who may access
   it, and how withdrawal/deletion is handled.
8. **Approver and authorization:** a named approver, role, authorization reference, approval
   date and validity period.
9. **Signing key custody:** who generates, holds, uses and rotates
   `PAD_VALIDATION_SIGNING_KEY`; how separation of duties is enforced.
10. **Threshold policy:** which method (`target_bpcer`, `eer`, `fixed`) is approved, the
    target, and how the selected threshold will be wired to the live decision policy.
11. **Error policy:** acceptance of `fail_closed` behavior and the operational response when
    PAD is unavailable or inconclusive.
12. **Re-evaluation triggers:** model change, preprocessing change, camera change, attack
    trend change, incident, and a scheduled review interval.
13. **Deployment and rollback:** who may set `PAD_VALIDATED=1`, under what evidence, and how
    it is rolled back without affecting manual attendance.

## 7. Required answers

### 7.1 Is identity leakage technically prevented?

**PARTIALLY VERIFIED.** The evaluator rejects any `subject_id` that appears in both
calibration and test, and rejects byte-identical image files across the dataset. It cannot
prove that declared subject IDs correspond to distinct people, detect near-duplicate video
frames, or prove that the upstream training data excluded the test identities. Those remain
dataset-governance and manual-audit obligations, not code guarantees.

### 7.2 Are APCER/BPCER/ACER mathematically correct?

**VERIFIED** for the implemented definitions. Score is spoof probability; an attack is
accepted when `spoof_score < threshold`; a bona-fide sample is rejected when
`spoof_score >= threshold`. APCER = accepted attacks / attacks; BPCER = rejected bona-fide
samples / bona-fide samples; ACER = (APCER + BPCER) / 2. Known-value tests cover zero
errors, all attacks accepted, BPCER 0.25, ACER 0.125 and confusion counts. ROC-AUC uses
attack as positive and average ranks for ties; undefined AUC is `None`, never zero.

### 7.3 Is threshold tuning isolated from held-out testing?

**VERIFIED.** `select_threshold()` reads only calibration records. A regression test flips
every test score and proves the selected threshold is unchanged. The test split is used once,
after the threshold is fixed, for the reported metrics.

### 7.4 Are confidence intervals appropriate?

**PARTIALLY VERIFIED.** Wilson intervals are appropriate for binomial APCER/BPCER and
per-attack APCER. ACER uses a subject-level cluster bootstrap with a fixed seed and a
recorded resample count, which respects identity clustering better than an i.i.d. bootstrap.
Small samples produce wide intervals and sometimes `null`; they are not replaced with zero.
The method is not a full hierarchical Bayesian model and should be read with the reported
counts.

### 7.5 Can incomplete or invalid evidence ever produce a pass?

**No, in the tested paths — IMPLEMENTED fail-closed.** A missing dataset, consent,
attack type, score, criterion, report, approval, authorization, signature or signing key is
rejected. A failing per-attack category, insufficient counts, expired approval, mismatched
hash/fingerprint, synthetic report, `exclude` error policy or unmet BPCER target is
rejected. The manifest's own `evaluation.accepted`/`deployment.approved` flags are
insufficient without a valid artifact. The residual trust assumption is that a holder of
the signing key acts honestly; that is a custody decision, not a code bypass.

### 7.6 Is evaluation reproducible?

**PARTIALLY VERIFIED.** The framework now records the model hash/size, preprocessing and
class-mapping fingerprints, dataset manifest and media/content inventory hashes, scores
hash, split counts, threshold and method, criteria version, metric and CI definitions,
software versions and a timestamp. The report is canonical JSON and atomically written. A
real evaluation has not been run, so end-to-end reproducibility on institutional data is
not yet demonstrated.

### 7.7 What exact dataset and institutional decisions are required before real evaluation?

**BLOCKED.** Required dataset: a consented, identity-disjoint collection following Section 5,
with held-out test identities never used for tuning, unique image files, a pinned media
inventory, per-sample spoof scores and `fail_closed` error handling. Required institutional
decisions: every item in Section 6, especially versioned acceptance thresholds, minimum
counts, attack taxonomy, named approver, authorization reference, validity period and
signing-key custody. Until both exist, no real APCER/BPCER/ACER/ROC-AUC claim can be made and
no deployment approval is possible.

## 8. Verification performed

Commands and results after the changes:

```text
venv\Scripts\python.exe -m pytest ml_engine/tests -q
67 passed, 1 skipped

cd backend
..\venv\Scripts\python.exe -m pytest tests -q
128 passed, 2 skipped

venv\Scripts\python.exe -m pytest backend/tests ml_engine/tests -q
195 passed, 3 skipped, 609 warnings in 64.16s (0:01:04)

venv\Scripts\python.exe -m compileall -q ml_engine backend scripts
exit 0
```

Initial Phase 4A suite (before continuation fixes): **186 passed, 3 skipped** (combined run; 0 failures, 0 errors).
Final suite after continuation fixes (verified rerun): **195 passed, 3 skipped** overall (**67 passed, 1 skipped** ML; **128 passed, 2 skipped** backend; component totals 195 passed, 3 skipped).

New or strengthened regression coverage:

- non-synthetic dataset without media is rejected;
- media inventory hash is computed and reported;
- URL/absolute/traversal media roots and files are rejected;
- duplicate image content is rejected;
- inventory hash mismatch is rejected;
- missing criteria can never pass;
- weak per-attack APCER fails despite good overall metrics;
- threshold direction and reproducibility fields are present;
- impossible BPCER target with a high bona-fide score cannot accept every attack;
- all-attacks-accepted APCER/BPCER/ACER values and tied ROC-AUC;
- validation artifact requires criteria version, per-attack ceiling and minimum counts;
- failed report acceptance, fingerprint mismatch and `exclude` policy are rejected;
- a missing signing key or signature is rejected.

The end-to-end CLI self-test was rerun on a synthetic dataset with `--allow-synthetic`; it
printed model hash, dataset/scores hashes, threshold, metrics, acceptance checks and report
SHA-256, and exited 0. The generated report is not evidence and was removed.

## 9. Stop condition

Phase 4A stops here. This audit authorises **no** data collection, **no** evaluation run on
real people's images, **no** approval artifact, **no** `PAD_VALIDATED=1`, and **no**
automatic attendance. The next action requires institutional decisions and a consented
dataset, followed by the threshold-to-liveness wiring fix and a fresh validation.
