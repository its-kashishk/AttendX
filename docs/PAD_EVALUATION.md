# PAD Evaluation and Deployment Approval

Status: **FRAMEWORK IMPLEMENTED; MODEL NOT EVALUATED.** No consented presentation-attack
dataset is present in this repository. No APCER/BPCER/ACER, accuracy, latency or robustness
number is claimed for the supplied `pad_model.onnx`. Automatic attendance remains disabled.

A working ONNX Runtime session, byte-identical provenance and preprocessing parity are not
anti-spoofing evidence. This document defines the dataset, the implemented tooling, the
metrics and the deployment gate.

## 1. Dataset requirements

- Consented subjects; written purpose limitation and retention policy.
- **Identity-disjoint** partitions: no subject appears in more than one of
  calibration/test (and training, if any). The evaluator rejects leakage.
- Bona fide samples across:
  - lighting: daylight, indoor, low light, backlight;
  - distance: near, normal, far;
  - camera: laptop webcam, phone front camera, CCTV/ESP32 where applicable;
  - accessories: glasses, mask (if in scope), head coverings.
- Attacks:
  - printed photograph (A4/phone-sized, glossy/matte);
  - mobile-screen replay (static image and video);
  - tablet/laptop video replay;
  - optional 3D mask if in scope.
- Record device, resolution, distance, lighting, attack type and subject ID as
  metadata. Keep raw media access-controlled.

Suggested minimum: ≥30 identities; ≥10 bona fide and ≥5 attacks per subject per condition;
more for subgroup claims. Document the actual counts.

## 2. Implemented framework

| Component | Purpose |
|---|---|
| `ml_engine/anti_spoofing/evaluation.py` | Dataset/scores validation, leakage guard, threshold selection, metrics, report writing/verification |
| `scripts/evaluate_pad.py` | CLI with explicit consent/synthetic guards and acceptance checks |
| `ml_engine/tests/test_pad_evaluation.py` | Known-value metric tests, leakage/consent/error tests, report pinning |
| `backend/calibration/pad_validation.example.json` | Strict artifact template, never loaded |
| `backend/app/services/pad_validation.py` | Hash-bound artifact validator |

The evaluator never invents scores or metrics. It performs threshold selection on the
**calibration** split only, then one evaluation on the held-out **test** split.

## 3. Dataset manifest format

```json
{
  "schema_version": 1,
  "synthetic": false,
  "dataset": {
    "name": "AttendAI PAD evaluation 2026",
    "provenance": "consented protocol, sites, dates, retention",
    "license": "institution-internal",
    "consent_documented": true,
    "identity_disjoint": true,
    "media_manifest_sha256": "<required 64-hex hash of the media inventory>"
  },
  "media": {"root": "media"},
  "samples": [
    {
      "sample_id": "s0001",
      "subject_id": "sub-014",
      "split": "calibration",
      "label": "bona_fide",
      "file": "s0001.png",
      "file_sha256": "<optional per-file 64-hex hash>",
      "condition": {"lighting": "day", "device": "webcam", "distance": "near"}
    },
    {
      "sample_id": "s0002",
      "subject_id": "sub-014",
      "split": "calibration",
      "label": "attack",
      "attack_type": "print",
      "file": "s0002.png",
      "file_sha256": "<optional per-file 64-hex hash>",
      "condition": {"lighting": "day", "device": "webcam", "distance": "near"}
    }
  ]
}
```

Rules enforced at load time:

- `consent_documented` and `identity_disjoint` must be `true`;
- a non-synthetic dataset must declare `media.root` and one relative `file` per sample;
  `media.root` may not be an absolute path or a URL and must stay inside the manifest
  directory. Every file must exist, decode as an image, and be unique by path and by
  SHA-256 content hash;
- `dataset.media_manifest_sha256` is mandatory for a non-synthetic dataset and must equal
  the canonical hash of the `{sample_id: file_sha256}` inventory. The evaluator recomputes
  the inventory; it is never trusted blindly;
- `split` must be `calibration` or `test`, and both must be present;
- each split must contain both `bona_fide` and `attack` samples;
- every attack sample must name a non-empty `attack_type`; bona fide samples must not;
- sample IDs, file paths and image contents are unique; identities may not cross splits;
- at least one attack type must exist in the test split;
- invalid samples are never silently dropped. Any malformed sample aborts the run.

`synthetic: true` is allowed only for framework self-tests and is flagged in the report;
the CLI additionally requires `--allow-synthetic`. A synthetic report can never satisfy the
deployment validator.

## 4. Scores format

Produced by running the frozen artifact through the verified preprocessing pipeline, one
entry per sample:

```json
[
  {"sample_id": "s0001", "score": 0.07},
  {"sample_id": "s0002", "score": 0.91},
  {"sample_id": "s0003", "error": "no face detected"}
]
```

Also accepted: `{"scores": [...]}`, a mapping `{sample_id: score}` or
`{sample_id: {"score"|"error": ...}}`, and JSON Lines (`.jsonl`).

- `score` is the **spoof probability** in `[0, 1]` for the installed model.
- Missing scores, duplicate IDs and unknown IDs are errors.
- `error_policy=fail_closed` (default) treats an inference error as a spoof signal
  (`score=1.0`) and reports the count.
- `error_policy=exclude` refuses to score calibration failures; test failures are excluded
  and reported separately. A report produced with `exclude` is not accepted by the
  deployment validator, because dropping failed samples can flatter the metrics.

## 5. Threshold methodology

Selected on the calibration split only:

- `target_bpcer` (default): the lowest threshold whose calibration BPCER ≤ target
  (strictest attack rejection while honouring the BPCER ceiling). If no observed score
  meets the ceiling, the highest observed score is retained, `target_met=false` is
  recorded, and the acceptance criteria are left to fail rather than silently accepting
  every attack;
- `eer`: the threshold minimising `|APCER − BPCER|`, then ACER;
- `fixed`: an explicitly supplied threshold.

Threshold, method, target and calibration metrics are recorded in the report. The test
split is never used to choose the threshold.

## 6. Metrics

- **APCER** = attack samples classified as bona fide / total attack samples.
- **BPCER** = bona fide samples classified as attack / total bona fide samples.
- **ACER** = (APCER + BPCER) / 2.
- **ROC-AUC** (attack is positive), confusion matrix and accuracy.
- **Per-attack APCER** with sample counts and a Wilson 95% interval.
- **Confidence intervals**: Wilson 95% for APCER/BPCER and per-attack APCER;
  subject-level cluster bootstrap (percentile, fixed seed, resample count recorded) for
  ACER. Small-sample intervals are reported honestly; an undefined interval is `null`,
  never replaced by zero.
- **Subgroups**: lighting, device and distance when present. A subgroup lacking both labels
  is reported as unevaluated rather than silently omitted.
- **Threshold direction**: scores are spoof probabilities; a sample is rejected when
  `spoof_score >= threshold`. The report records this direction explicitly.

## 7. Run the evaluation

```powershell
.\venv\Scripts\python.exe scripts\evaluate_pad.py `
  --dataset-manifest evaluation\pad_dataset.json `
  --scores evaluation\pad_scores.jsonl `
  --output evaluation\pad_evaluation_report.json `
  --criteria evaluation\institutional_criteria.json `
  --target-bpcer 0.01
```

`institutional_criteria.json` must be explicit and versioned. Without `--criteria` the CLI
uses clearly labelled `example-unapproved` defaults only for framework self-tests; those
defaults are not an institutional standard and the deployment validator still requires a
real approval artifact.

The CLI:

- refuses to overwrite an existing report without `--force`;
- refuses synthetic data without `--allow-synthetic` (and still marks it as non-evidence);
- writes a canonical JSON report and prints its SHA-256;
- exits non-zero when acceptance criteria fail;
- **does not approve anything**. Approval is a separate human/institutional artifact.

## 8. Acceptance criteria (institution-defined example)

Do not copy these as results. The criteria object must include every field below; a missing
field is an error, not a default:

```json
{
  "version": "institution-risk-policy-2026-01",
  "max_apcer": 0.05,
  "max_bpcer": 0.05,
  "max_acer": 0.05,
  "min_roc_auc": 0.90,
  "max_per_attack_apcer": 0.05,
  "min_identities": 30,
  "min_bona_fide": 300,
  "min_attack": 150,
  "min_attack_types": 2
}
```

The numbers above are illustrative, not approved. The institution must set them from its
risk assessment. The held-out checks are APCER, BPCER, ACER, ROC-AUC, **every** per-attack
APCER, and the minimum evidence counts. Overall metrics cannot mask one weak attack type.
Additional institutional requirements (p95 latency, subgroup ceilings, zero unhandled
inference errors) must be measured separately and recorded; the framework does not invent
them.

## 9. Hash-bound validation artifact

`backend/app/services/pad_validation.py` validates
`backend/calibration/pad_validation.json` (override with `PAD_VALIDATION_PATH`). It is
**not** the recognition calibration artifact. A valid artifact binds:

- the exact model SHA-256 and size;
- the verified preprocessing spec and class mapping, matching the active manifest;
- a consented, identity-disjoint dataset with positive counts and attack types;
- a pinned dataset-manifest hash, scores hash and report hash;
- completed evaluation, threshold and criteria;
- APCER/BPCER/ACER/ROC-AUC and **every** per-attack APCER against the criteria;
- versioned criteria and the minimum identity/bona fide/attack/attack-type counts;
- a report whose `acceptance.passed` is true, whose criteria version matches, and which
  records software versions, metric definitions and CI methods;
- matching preprocessing and class-mapping fingerprints between report, artifact and
  active manifest;
- `fail_closed` error policy and a met `target_bpcer` when that method was used;
- a non-expired approval and explicit institutional authorization;
- a valid HMAC-SHA256 signature. `PAD_VALIDATION_SIGNING_KEY` must be configured and the
  artifact must carry the matching signature; a missing key or signature is rejected.

The validator rejects missing fields, bad hashes, unverified preprocessing/mapping,
incomplete evaluation, synthetic reports, metric/report/fingerprint mismatches, a weak
per-attack category, insufficient counts, expired approvals, missing authorization, path
traversal and model/artifact mismatches. Any rejection yields `PAD_VALIDATION_INVALID`;
absence yields `PAD_VALIDATION_UNAVAILABLE`. Both keep PAD unvalidated.

Template: `backend/calibration/pad_validation.example.json` (never valid, never loaded).
Report numbers must match the artifact exactly; the validator re-hashes the report and
compares the metrics, threshold and sample count.

## 10. Deployment rules

- `evaluated=true` alone is never sufficient.
- The approval must bind the exact model hash, preprocessing, class mapping, dataset
  manifest, scores, report, threshold and criteria version.
- A changed threshold, model, preprocessing, dataset, scores, criteria version or report
  invalidates the approval.
- The application additionally requires `PAD_VALIDATED=1`; even then a failed PAD result
  can never be overridden by a high recognition score.
- **Known gap:** the live policy in `ml_engine/anti_spoofing/liveness.py` still uses the
  configuration defaults `PAD_REAL_THRESHOLD=0.80` / `PAD_FAKE_THRESHOLD=0.20` rather than
  the evaluated `spoof_score` threshold. Automatic attendance is disabled, so this cannot
  currently admit anyone, but the evaluated threshold must be wired to the decision policy
  before any deployment approval. This is recorded as a Phase 4A blocker.
- Re-evaluate after any model, preprocessing or camera-pipeline change and on a defined
  schedule (e.g. annually or when attack trends change).

## 11. Current outcome

No consented dataset has been evaluated. The installed artifact has verified provenance,
preprocessing and class mapping, but `evaluation.accepted=false`,
`deployment.approved=false` and no `pad_validation.json` exists. PAD therefore remains
**PAD_UNVALIDATED**; automatic attendance stays disabled and faculty confirmation is the
supported path. The upstream CelebA Spoof figures are the authors' reported numbers, not a
local evaluation.
