# Recognition Threshold Calibration

Automatic webcam attendance is **disabled** until a valid, hash-bound calibration artifact
is installed. A threshold value alone (env var or Settings page) is not calibration: the
backend additionally requires the artifact described here, and a validated PAD model.

## 1. What is calibrated

- **Score**: cosine similarity between L2-normalised SFace embeddings, in `[-1, 1]`.
- **Default threshold**: `RECOGNITION_THRESHOLD=0.42` (persisted value is authoritative).
- The matcher also rejects near-ties (ambiguity margin) independent of the threshold.

Do **not** present demo data as measured accuracy. No FAR/FRR number is claimed in this
repository until a real evaluation is run.

## 2. Dataset requirements

- Consented subjects and documented purpose/retention.
- **Identity-disjoint** evaluation identities: people used for calibration/evaluation must
  not be the enrolled classroom identities and must not appear in more than one partition.
- Per identity: ≥2 genuine query images (different lighting/pose) plus impostor comparisons
  against other identities; include unknown persons and low-quality captures.
- Record counts, device, lighting and protocol in the report.

## 3. Procedure

1. Enroll a gallery from the calibration partition; keep query images separate.
2. Score genuine and impostor pairs. Compute FAR/FRR over a threshold sweep.
3. Choose the operating threshold under an institution-defined FAR ceiling (and an FRR
   ceiling), e.g. FAR ≤ 0.01, FRR ≤ 0.05. Record the ROC points you used.
4. Freeze the threshold, model version and checksum. Evaluate **once** on a held-out test
   partition and report the result honestly, including confidence intervals.
5. Produce a machine-readable `evaluation_report.json` and write
   `backend/calibration/recognition_calibration.json` from
   `recognition_calibration.example.json`.

The offline helper (if present) is `python -m ml_engine.evaluation.evaluate ...`; it does
not authorise attendance and does not replace the artifact.

## 4. Artifact schema (validated by `backend/app/services/calibration.py`)

```jsonc
{
  "schema_version": 1,
  "model": { "version": "<active SFace version>", "sha256": "<SFace checksum>", "embedding_dim": 128 },
  "threshold": 0.42,
  "dataset": {
    "provenance": "consented, identity-disjoint set: protocol, sites, dates",
    "consent_documented": true,
    "identity_disjoint": true,
    "identities": 0, "genuine_pairs": 0, "impostor_pairs": 0
  },
  "criteria": { "max_far": 0.01, "max_frr": 0.05 },
  "metrics": {
    "far": 0.0, "frr": 0.0,
    "genuine_acceptance_rate": 0.0, "wrong_identity_acceptance_rate": 0.0,
    "roc": [ { "threshold": 0.36, "far": 0.02, "frr": 0.03 },
             { "threshold": 0.42, "far": 0.01, "frr": 0.04 } ]
  },
  "evaluation_report": { "path": "evaluation_report.json", "sha256": "<64-hex>" },
  "approval": {
    "approved": true, "approved_by": "<name/role>",
    "approved_at": "<ISO-8601>", "valid_until": "<ISO-8601>"
  },
  "signature": null
}
```

The validator rejects the artifact unless **all** hold:

- `schema_version == 1`;
- model version, checksum and embedding dimension equal the active SFace model;
- `threshold` equals the live persisted threshold (±1e-6);
- dataset provenance is non-empty, consent and identity-disjoint flags are true, and
  identity/genuine/impostor counts are positive;
- FAR/FRR/GAR/wrong-identity rates are in `[0,1]`, meet `criteria.max_far`/`max_frr`, and
  at least two ROC points are present;
- the evaluation report stays inside the calibration directory and its SHA-256 matches;
- approval is true, names an approver, has a valid window and is not expired;
- if `CALIBRATION_SIGNING_KEY` is set, an HMAC-SHA256 `signature` matches.

Any changed model, threshold or report invalidates the artifact automatically. Missing ⇒
`CALIBRATION_UNAVAILABLE`; present but failing ⇒ `CALIBRATION_INVALID`. Both disable
automatic attendance; manual and faculty-approved CCTV paths are unaffected.

## 5. Enabling automatic attendance

Only after a **valid calibration artifact** *and* a **validated PAD model** (see
`PAD_EVALUATION.md`) should the deployment expect `automatic_attendance_enabled: true` on
`/api/recognition/status`. Even then, an individual PAD failure or low score still blocks
that attendance event. Set `PAD_VALIDATED=1` only after the PAD evaluation is approved.

## 6. Separate PAD validation artifact

Recognition calibration does **not** validate anti-spoofing. The PAD model has its own
hash-bound artifact, `backend/calibration/pad_validation.json` (override with
`PAD_VALIDATION_PATH`), validated by `backend/app/services/pad_validation.py`. It binds
the exact PAD model SHA-256/size, the verified preprocessing and class mapping, a consented
identity-disjoint evaluation with pinned dataset/scores/report hashes, measured
APCER/BPCER/ACER/ROC-AUC and per-attack APCER, and a non-expired institutional approval and
authorization. The template is `pad_validation.example.json`; it is never loaded and is
never valid.

Absent ⇒ `PAD_VALIDATION_UNAVAILABLE`; invalid ⇒ `PAD_VALIDATION_INVALID`. Both keep PAD
unvalidated and automatic attendance disabled. The PAD evaluation CLI is
`scripts/evaluate_pad.py`; full schema and metrics are in
[`PAD_EVALUATION.md`](PAD_EVALUATION.md).
