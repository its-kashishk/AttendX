"""Reproducible PAD evaluation (ISO/IEC 30107-3 style metrics).

This module is deliberately data-driven: it never invents scores or metrics.  A
caller must supply

* a dataset manifest describing consented samples, labels, attack types and
  identity-disjoint calibration/test splits, and
* a scores file produced by running the frozen artifact through the verified
  preprocessing pipeline.

The framework then selects an operating threshold on the calibration split
only, evaluates once on the held-out test split, and writes a report whose
SHA-256 can be pinned by the validation artifact.

Nothing here enables automatic attendance.  A report is evidence for a human
approval decision, not an approval.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from ml_engine.anti_spoofing.preprocess import canonical_sha256

SCHEMA_VERSION = 1
SPLITS = ("calibration", "test")
LABELS = ("bona_fide", "attack")
DEFAULT_Z = 1.959963984540054
METRIC_DEFINITIONS = {
    "apcer": "attack samples with spoof_score < threshold, divided by attack samples",
    "bpcer": "bona-fide samples with spoof_score >= threshold, divided by bona-fide samples",
    "acer": "(APCER + BPCER) / 2",
    "roc_auc": "rank-based area under the ROC curve with attack as the positive class",
    "per_attack": "APCER computed separately for each attack_type",
    "confusion": ("bona_fide_accepted/bona_fide_rejected/attack_accepted/attack_rejected; "
                  "attack_accepted is an APCER error"),
}
CI_METHOD = {
    "apcer": "Wilson score interval, 95% two-sided",
    "bpcer": "Wilson score interval, 95% two-sided",
    "acer": "subject-level cluster bootstrap, 95% percentile, fixed seed",
    "per_attack": "Wilson score interval, 95% two-sided",
}


class EvaluationError(ValueError):
    """Raised when evaluation input is missing, inconsistent or unsafe."""


def class_mapping_fingerprint(mapping: dict) -> str:
    """Stable fingerprint of the output-class semantics (not the whole file)."""
    return canonical_sha256({
        "real_class_index": int(mapping["real_class_index"]),
        "fake_class_index": int(mapping["fake_class_index"]),
        "output_kind": str(mapping.get("output_kind") or "").lower(),
    })


def environment_fingerprint() -> dict:
    """Record the software that produced the report."""
    try:
        import cv2

        opencv = cv2.__version__
    except Exception:  # pragma: no cover - OpenCV is a hard requirement for media
        opencv = None
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "numpy": np.__version__,
        "opencv": opencv,
    }


def sha256_file(path: Path | str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EvaluationError(f"{field} must be a non-empty string")
    return value.strip()


def _probability(value: Any, field: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise EvaluationError(f"{field} must be numeric") from exc
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise EvaluationError(f"{field} must be a finite probability in [0, 1]")
    return number


def _sha(value: Any, field: str) -> str:
    text = _text(value, field).lower()
    if len(text) != 64 or any(ch not in "0123456789abcdef" for ch in text):
        raise EvaluationError(f"{field} must be a 64-hex SHA-256")
    return text


def _media_root(manifest_path: Path, media: dict) -> Path:
    root = _text(media.get("root"), "media.root")
    if "://" in root or Path(root).is_absolute():
        raise EvaluationError("media.root must be a relative directory, not a URL or absolute path")
    base = manifest_path.parent.resolve()
    candidate = (base / root).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise EvaluationError("media.root must stay inside the dataset manifest directory") from exc
    if not candidate.is_dir():
        raise EvaluationError("media.root is not a directory")
    return candidate


def _media_file(root: Path, value: Any, index: int) -> tuple[str, Path]:
    relative = _text(value, f"samples[{index}].file")
    if "://" in relative or Path(relative).is_absolute():
        raise EvaluationError(f"samples[{index}].file must be a relative file path, not a URL")
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise EvaluationError(f"samples[{index}].file escapes the media root") from exc
    if not candidate.is_file():
        raise EvaluationError(f"samples[{index}].file does not exist: {relative}")
    return relative, candidate


def _decode_image(path: Path, index: int):
    try:
        import cv2
    except ImportError as exc:  # pragma: no cover - OpenCV is a project dependency
        raise EvaluationError("OpenCV is required to validate dataset images") from exc
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        raise EvaluationError(f"samples[{index}].file is not a readable image: {path.name}")
    return image


def _dhash_hex(image, *, size: int = 8) -> str:
    """Return a local difference-hash for diagnostic near-duplicate screening.

    This is not an identity proof and is not used for automatic rejection.
    """
    try:
        import cv2
    except ImportError as exc:  # pragma: no cover
        raise EvaluationError("OpenCV is required to compute perceptual hashes") from exc
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (size + 1, size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    bits = np.packbits(diff.astype(np.uint8).reshape(-1))
    return bits.tobytes().hex()


def _hamming_hex(left: str, right: str) -> int:
    return int((int(left, 16) ^ int(right, 16)).bit_count())


def _media_inventory(records: Iterable[dict]) -> dict[str, str]:
    return {record["sample_id"]: record["file_sha256"]
            for record in records if record.get("file_sha256")}


def load_dataset_manifest(path: Path | str, *, include_meta: bool = False):
    """Load and validate a dataset manifest.

    Returns ``(manifest, records)`` by default for backward compatibility.
    When ``include_meta=True`` returns ``(manifest, records, meta)`` including
    identity-leakage and duplicate-screening evidence.
    """
    path = Path(path)
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - report exact failure class
        raise EvaluationError(f"dataset manifest is not readable JSON: {type(exc).__name__}") from exc
    if not isinstance(manifest, dict):
        raise EvaluationError("dataset manifest must be a JSON object")
    if int(manifest.get("schema_version", 0)) != SCHEMA_VERSION:
        raise EvaluationError(f"dataset manifest schema_version must be {SCHEMA_VERSION}")

    dataset = manifest.get("dataset")
    if not isinstance(dataset, dict):
        raise EvaluationError("dataset must be an object")
    _text(dataset.get("name"), "dataset.name")
    _text(dataset.get("provenance"), "dataset.provenance")
    _text(dataset.get("license"), "dataset.license")
    if dataset.get("consent_documented") is not True:
        raise EvaluationError("dataset.consent_documented must be true")
    if dataset.get("identity_disjoint") is not True:
        raise EvaluationError("dataset.identity_disjoint must be true")
    expected_media_sha = dataset.get("media_manifest_sha256")
    if expected_media_sha is not None:
        expected_media_sha = _sha(expected_media_sha, "dataset.media_manifest_sha256")
    training_subject_ids = None
    training_ids = dataset.get("training_subject_ids")
    if training_ids is not None:
        if (not isinstance(training_ids, list) or not training_ids
                or not all(isinstance(item, str) and item.strip() for item in training_ids)):
            raise EvaluationError("dataset.training_subject_ids must be a non-empty list of strings")
        training_subject_ids = {item.strip() for item in training_ids}

    synthetic = manifest.get("synthetic") is True
    media = manifest.get("media")
    if media is None:
        if not synthetic:
            raise EvaluationError(
                "non-synthetic datasets must declare media.root and one file per sample"
            )
        if expected_media_sha is not None:
            raise EvaluationError("dataset.media_manifest_sha256 requires a media inventory")
        root = None
    else:
        if not isinstance(media, dict):
            raise EvaluationError("media must be an object")
        if expected_media_sha is None:
            raise EvaluationError(
                "non-synthetic datasets must pin dataset.media_manifest_sha256"
            )
        root = _media_root(path, media)

    samples = manifest.get("samples")
    if not isinstance(samples, list) or not samples:
        raise EvaluationError("dataset.samples must be a non-empty list")

    records: list[dict] = []
    seen: set[str] = set()
    seen_files: set[str] = set()
    seen_digests: dict[str, str] = {}
    perceptual_hashes: dict[str, dict[str, str]] = {}
    for index, raw in enumerate(samples):
        if not isinstance(raw, dict):
            raise EvaluationError(f"samples[{index}] must be an object")
        sample_id = _text(raw.get("sample_id"), f"samples[{index}].sample_id")
        if sample_id in seen:
            raise EvaluationError(f"duplicate sample_id {sample_id!r}")
        seen.add(sample_id)
        subject_id = _text(raw.get("subject_id"), f"samples[{index}].subject_id")
        split = _text(raw.get("split"), f"samples[{index}].split").lower()
        if split not in SPLITS:
            raise EvaluationError(f"samples[{index}].split must be calibration or test")
        label = _text(raw.get("label"), f"samples[{index}].label").lower()
        if label not in LABELS:
            raise EvaluationError(f"samples[{index}].label must be bona_fide or attack")
        attack_type = raw.get("attack_type")
        if label == "attack":
            attack_type = _text(attack_type, f"samples[{index}].attack_type")
        elif attack_type not in (None, ""):
            raise EvaluationError(f"samples[{index}] bona_fide must not declare an attack_type")
        else:
            attack_type = None
        condition = raw.get("condition")
        if condition is not None and not isinstance(condition, dict):
            raise EvaluationError(f"samples[{index}].condition must be an object or null")
        record = {
            "sample_id": sample_id,
            "subject_id": subject_id,
            "split": split,
            "label": label,
            "attack_type": attack_type,
            "condition": condition or {},
        }
        file_value = raw.get("file")
        expected_hash = raw.get("file_sha256")
        if root is None:
            if file_value not in (None, ""):
                raise EvaluationError(
                    f"samples[{index}].file requires a media inventory; synthetic data may omit it"
                )
            if expected_hash not in (None, ""):
                raise EvaluationError(
                    f"samples[{index}].file_sha256 requires a media inventory"
                )
        else:
            relative, file_path = _media_file(root, file_value, index)
            if relative in seen_files:
                raise EvaluationError(f"duplicate media file {relative!r}")
            seen_files.add(relative)
            digest = sha256_file(file_path)
            if expected_hash not in (None, ""):
                expected_hash = _sha(expected_hash, f"samples[{index}].file_sha256")
                if expected_hash != digest:
                    raise EvaluationError(
                        f"samples[{index}].file_sha256 does not match {relative}"
                    )
            if digest in seen_digests:
                raise EvaluationError(
                    f"duplicate image content: {relative!r} and {seen_digests[digest]!r}"
                )
            seen_digests[digest] = relative
            image = _decode_image(file_path, index)
            record["file"] = relative
            record["file_sha256"] = digest
            record["perceptual_hash"] = _dhash_hex(image)
            perceptual_hashes.setdefault(record["perceptual_hash"], {})[sample_id] = relative
        records.append(record)

    splits = {record["split"] for record in records}
    if splits != set(SPLITS):
        raise EvaluationError("dataset must contain both calibration and test samples")
    identity = check_identity_disjoint(records, training_subject_ids=training_subject_ids)
    for split in SPLITS:
        labels = {record["label"] for record in records if record["split"] == split}
        if labels != set(LABELS):
            raise EvaluationError(f"{split} split must contain bona_fide and attack samples")
    test_attacks = {record["attack_type"] for record in records
                    if record["split"] == "test" and record["label"] == "attack"}
    if not test_attacks:
        raise EvaluationError("test split must contain at least one attack type")
    if root is not None:
        inventory_sha = canonical_sha256(_media_inventory(records))
        if expected_media_sha != inventory_sha:
            raise EvaluationError("dataset.media_manifest_sha256 does not match the media inventory")
    duplicate_groups = [
        {"perceptual_hash": digest, "sample_ids": sorted(items.keys()), "files": sorted(items.values())}
        for digest, items in perceptual_hashes.items() if len(items) > 1
    ]
    report_meta = {
        "identity_disjoint": identity,
        "training_identity_disjoint": identity["training_identity_disjoint"],
        "training_subject_ids": sorted(training_subject_ids) if training_subject_ids is not None else None,
        "duplicate_screening": {
            "method": "exact dhash-64 match diagnostic screen over decoded media; exact SHA-256 duplicates rejected separately",
            "exact_duplicates_rejected": True,
            "perceptual_near_duplicate_groups": len(duplicate_groups),
            "groups": duplicate_groups[:25],
            "limitations": ("perceptual hash is a diagnostic only; it does not prove identity, "
                            "does not detect all near-duplicates, and may flag different people; "
                            "no images are uploaded or sent to external services"),
        },
    }
    if include_meta:
        return manifest, records, report_meta
    return manifest, records


def check_identity_disjoint(records: Iterable[dict], *,
                            training_subject_ids: set[str] | None = None) -> dict:
    """Reject any subject that appears in more than one split.

    Returns a summary safe to embed in a report.  This is the leakage guard:
    metrics from a split that shares identities with calibration or training are
    not held-out evidence.  Training identity separation is reported as
    UNVERIFIED when the upstream training identity list is unavailable.
    """
    by_split: dict[str, set[str]] = {split: set() for split in SPLITS}
    for record in records:
        by_split[record["split"]].add(record["subject_id"])
    shared = set()
    for left in SPLITS:
        for right in SPLITS:
            if left < right:
                shared |= by_split[left] & by_split[right]
    if shared:
        raise EvaluationError(
            f"identity leakage: {len(shared)} subject(s) appear in more than one split"
        )

    training_shared: dict[str, list[str]] = {}
    training_status = "UNVERIFIED"
    if training_subject_ids is not None:
        training_status = "VERIFIED_DISJOINT"
        for split, subjects in by_split.items():
            overlap = sorted(subjects & training_subject_ids)
            if overlap:
                training_shared[split] = overlap
                training_status = "LEAKAGE_DETECTED"
        if training_shared:
            raise EvaluationError(
                "identity leakage: evaluation subjects appear in the declared training set: "
                + ", ".join(f"{split}={len(ids)}" for split, ids in training_shared.items())
            )

    return {
        "disjoint": True,
        "subjects_by_split": {split: len(subjects) for split, subjects in by_split.items()},
        "shared_subjects": 0,
        "training_identity_disjoint": training_status,
        "training_subjects_declared": None if training_subject_ids is None else len(training_subject_ids),
        "training_overlap_by_split": training_shared,
        "method": ("manifest subject_id split check plus exact file SHA-256 duplicate rejection; "
                   "optional declared-training-subject overlap check"),
        "limitations": ("does not biometrically verify identity labels, detect near-duplicate "
                        "frames, or prove exclusion from the upstream training set when the "
                        "upstream training identity list is unavailable"),
    }


def load_scores(path: Path | str) -> dict[str, dict]:
    """Load a scores file (JSON list/object or JSON Lines)."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        raise EvaluationError(f"scores file is not readable: {type(exc).__name__}") from exc
    entries: list[Any]
    if path.suffix.lower() == ".jsonl":
        entries = []
        for line_number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise EvaluationError(f"scores line {line_number} is not JSON") from exc
    else:
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise EvaluationError("scores file is not valid JSON") from exc
        if isinstance(payload, list):
            entries = payload
        elif isinstance(payload, dict):
            if isinstance(payload.get("scores"), list):
                entries = payload["scores"]
            else:
                # ``{sample_id: score}`` or ``{sample_id: {score|error: ...}}``
                entries = [
                    {"sample_id": key,
                     **(value if isinstance(value, dict) else {"score": value})}
                    for key, value in payload.items()
                ]
        else:
            raise EvaluationError("scores JSON must be a list or an object")
    scores: dict[str, dict] = {}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise EvaluationError(f"scores[{index}] must be an object")
        sample_id = _text(entry.get("sample_id"), f"scores[{index}].sample_id")
        if sample_id in scores:
            raise EvaluationError(f"duplicate score for {sample_id!r}")
        error = entry.get("error")
        if error not in (None, ""):
            scores[sample_id] = {"error": _text(error, f"scores[{index}].error")}
            continue
        scores[sample_id] = {"score": _probability(entry.get("score"), f"scores[{index}].score")}
    return scores


def merge_scores(records: list[dict], scores: dict[str, dict], *,
                 error_policy: str = "fail_closed") -> list[dict]:
    """Join scores to samples without silently dropping anything."""
    if error_policy not in {"fail_closed", "exclude"}:
        raise EvaluationError("error_policy must be fail_closed or exclude")
    expected = {record["sample_id"] for record in records}
    unknown = set(scores) - expected
    if unknown:
        raise EvaluationError(f"scores contain {len(unknown)} unknown sample_id(s)")
    merged: list[dict] = []
    missing: list[str] = []
    for record in records:
        entry = scores.get(record["sample_id"])
        if entry is None:
            missing.append(record["sample_id"])
            continue
        item = dict(record)
        if "score" in entry:
            item["score"] = entry["score"]
            item["score_error"] = None
            item["substituted_from_error"] = False
        elif error_policy == "fail_closed":
            # Fail closed: an inference failure is treated as an attack signal.
            item["score"] = 1.0
            item["score_error"] = entry["error"]
            item["substituted_from_error"] = True
        else:
            item["score"] = None
            item["score_error"] = entry["error"]
            item["substituted_from_error"] = False
        merged.append(item)
    if missing:
        raise EvaluationError(f"{len(missing)} sample(s) have no score and no error record")
    return merged


def wilson_interval(successes: int, total: int, z: float = DEFAULT_Z) -> list[float] | None:
    """Two-sided Wilson score interval for a binomial proportion."""
    if total <= 0:
        return None
    if successes < 0 or successes > total:
        raise EvaluationError("successes must be between 0 and total")
    p = successes / total
    denominator = 1.0 + z * z / total
    centre = (p + z * z / (2.0 * total)) / denominator
    half = (z / denominator) * math.sqrt(p * (1.0 - p) / total + z * z / (4.0 * total * total))
    return [round(max(0.0, centre - half), 8), round(min(1.0, centre + half), 8)]


def roc_auc(labels: Iterable[int], scores: Iterable[float]) -> float | None:
    """Rank-based ROC-AUC with average ranks for ties (attack is positive)."""
    y = np.asarray(list(labels), dtype=np.int64)
    s = np.asarray(list(scores), dtype=np.float64)
    if y.size != s.size or y.size == 0:
        raise EvaluationError("labels and scores must be non-empty and equal length")
    if not np.isfinite(s).all():
        raise EvaluationError("scores contain non-finite values")
    positives = int(y.sum())
    negatives = int(y.size - positives)
    if positives == 0 or negatives == 0:
        return None
    order = np.argsort(s, kind="mergesort")
    sorted_scores = s[order]
    ranks = np.empty(s.size, dtype=np.float64)
    index = 0
    while index < s.size:
        end = index + 1
        while end < s.size and sorted_scores[end] == sorted_scores[index]:
            end += 1
        ranks[order[index:end]] = (index + 1 + end) / 2.0
        index = end
    rank_sum = float(ranks[y == 1].sum())
    auc = (rank_sum - positives * (positives + 1) / 2.0) / (positives * negatives)
    return round(float(auc), 8)


def _rates(scored: list[dict], threshold: float) -> dict:
    if not scored:
        raise EvaluationError("no scored samples")
    for item in scored:
        try:
            value = float(item["score"])
        except (KeyError, TypeError, ValueError) as exc:
            raise EvaluationError("scored samples must contain numeric scores") from exc
        if not math.isfinite(value):
            raise EvaluationError("scores contain non-finite values")
    bona = [item for item in scored if item["label"] == "bona_fide"]
    attacks = [item for item in scored if item["label"] == "attack"]
    if not bona or not attacks:
        raise EvaluationError("metrics require both bona_fide and attack samples")
    fp = sum(1 for item in bona if item["score"] >= threshold)
    tn = len(bona) - fp
    fn = sum(1 for item in attacks if item["score"] < threshold)
    tp = len(attacks) - fn
    bpcer = fp / len(bona)
    apcer = fn / len(attacks)
    acer = (apcer + bpcer) / 2.0
    per_attack: dict[str, dict] = {}
    for attack_type in sorted({item["attack_type"] for item in attacks}):
        subset = [item for item in attacks if item["attack_type"] == attack_type]
        accepted = sum(1 for item in subset if item["score"] < threshold)
        per_attack[attack_type] = {
            "samples": len(subset),
            "accepted_as_bona_fide": accepted,
            "apcer": round(accepted / len(subset), 8),
            "apcer_ci95": wilson_interval(accepted, len(subset)),
        }
    return {
        "threshold": round(float(threshold), 8),
        "samples": len(scored),
        "identities": len({item["subject_id"] for item in scored}),
        "bona_fide_samples": len(bona),
        "attack_samples": len(attacks),
        "apcer": round(apcer, 8),
        "bpcer": round(bpcer, 8),
        "acer": round(acer, 8),
        "roc_auc": roc_auc([1 if item["label"] == "attack" else 0 for item in scored],
                           [item["score"] for item in scored]),
        "confusion": {
            "bona_fide_accepted": tn,
            "bona_fide_rejected": fp,
            "attack_accepted": fn,
            "attack_rejected": tp,
        },
        "accuracy": round((tn + tp) / len(scored), 8),
        "per_attack": per_attack,
    }


def _subgroup_metrics(scored: list[dict], threshold: float, field: str) -> dict:
    groups: dict[str, list[dict]] = {}
    for item in scored:
        value = (item.get("condition") or {}).get(field)
        if value in (None, ""):
            continue
        groups.setdefault(str(value), []).append(item)
    output = {}
    for value, subset in sorted(groups.items()):
        labels = {item["label"] for item in subset}
        if labels != set(LABELS):
            # Report the omission rather than silently dropping a subgroup.
            output[value] = {
                "evaluated": False,
                "samples": len(subset),
                "reason": "subgroup requires both bona_fide and attack samples",
                "labels": sorted(labels),
            }
            continue
        rates = _rates(subset, threshold)
        rates["evaluated"] = True
        output[value] = rates
    return output


def select_threshold(records: list[dict], *, method: str = "target_bpcer",
                     target_bpcer: float = 0.01,
                     fixed_threshold: float | None = None) -> dict:
    """Choose an operating threshold on calibration data only."""
    calibration = [item for item in records
                   if item["split"] == "calibration" and item.get("score") is not None]
    if not calibration:
        raise EvaluationError("no scored calibration samples")
    if method not in {"target_bpcer", "eer", "fixed"}:
        raise EvaluationError("threshold method must be target_bpcer, eer or fixed")
    if method == "fixed":
        if fixed_threshold is None:
            raise EvaluationError("fixed threshold method requires fixed_threshold")
        threshold = _probability(fixed_threshold, "fixed_threshold")
        result = {"method": method, "threshold": threshold, "target_bpcer": None,
                  "target_met": True, "calibration": _rates(calibration, threshold)}
        return result

    target_bpcer = _probability(target_bpcer, "target_bpcer")
    candidates = sorted({item["score"] for item in calibration})
    if method == "eer":
        best = None
        for threshold in candidates:
            rates = _rates(calibration, threshold)
            key = (abs(rates["apcer"] - rates["bpcer"]), rates["acer"], threshold)
            if best is None or key < best[0]:
                best = (key, threshold, rates)
        assert best is not None
        return {"method": method, "threshold": round(float(best[1]), 8),
                "target_bpcer": None, "target_met": True, "calibration": best[2]}

    chosen = None
    for threshold in candidates:
        rates = _rates(calibration, threshold)
        if rates["bpcer"] <= target_bpcer:
            chosen = (threshold, rates)
            break
    if chosen is None:
        # No observed score satisfies the BPCER ceiling.  Keeping the highest
        # *overall* score is unsafe: when that score belongs to a bona-fide
        # sample, every attack lies below it and APCER becomes 1.0.  Anchor the
        # fallback at the highest attack score instead, so at least one attack is
        # still rejected.  Report that the target was not met and let acceptance
        # criteria fail; never accept every attack.
        attack_scores = [item["score"] for item in calibration if item["label"] == "attack"]
        threshold = max(attack_scores)
        rates = _rates(calibration, threshold)
        return {"method": method, "threshold": round(float(threshold), 8),
                "target_bpcer": target_bpcer,
                "target_met": rates["bpcer"] <= target_bpcer,
                "calibration": rates}
    return {"method": method, "threshold": round(float(chosen[0]), 8),
            "target_bpcer": target_bpcer, "target_met": True,
            "calibration": chosen[1]}


def bootstrap_interval(records: list[dict], threshold: float, *,
                       resamples: int = 1000, seed: int = 20261214) -> dict | None:
    """Subject-level bootstrap CI for APCER/BPCER/ACER on the test split."""
    test = [item for item in records if item["split"] == "test" and item.get("score") is not None]
    subjects: dict[str, list[dict]] = {}
    for item in test:
        subjects.setdefault(item["subject_id"], []).append(item)
    if len(subjects) < 2:
        return None
    rng = np.random.default_rng(seed)
    keys = sorted(subjects)
    apcers, bpcers, acers = [], [], []
    for _ in range(max(1, int(resamples))):
        sample = rng.choice(keys, size=len(keys), replace=True)
        pooled = [item for key in sample for item in subjects[str(key)]]
        if {item["label"] for item in pooled} != set(LABELS):
            continue
        rates = _rates(pooled, threshold)
        apcers.append(rates["apcer"])
        bpcers.append(rates["bpcer"])
        acers.append(rates["acer"])
    if not acers:
        return None

    def interval(values: list[float]) -> list[float]:
        return [round(float(np.percentile(values, 2.5)), 8),
                round(float(np.percentile(values, 97.5)), 8)]

    return {
        "method": "subject_bootstrap",
        "resamples": len(acers),
        "seed": seed,
        "apcer": interval(apcers),
        "bpcer": interval(bpcers),
        "acer": interval(acers),
    }


def _positive_int(value: Any, field: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise EvaluationError(f"{field} must be a positive integer") from exc
    if number < 1 or float(value) != number:
        raise EvaluationError(f"{field} must be a positive integer")
    return number


def normalize_criteria(criteria: dict | None) -> dict | None:
    """Validate and normalise institution-supplied acceptance criteria.

    Criteria must be explicit, versioned and include a per-attack ceiling and
    minimum held-out evidence counts.  No defaults are invented here.
    """
    if criteria is None:
        return None
    if not isinstance(criteria, dict):
        raise EvaluationError("criteria must be an object")
    return {
        "version": _text(criteria.get("version"), "criteria.version"),
        "max_apcer": _probability(criteria.get("max_apcer"), "criteria.max_apcer"),
        "max_bpcer": _probability(criteria.get("max_bpcer"), "criteria.max_bpcer"),
        "max_acer": _probability(criteria.get("max_acer"), "criteria.max_acer"),
        "min_roc_auc": _probability(criteria.get("min_roc_auc"), "criteria.min_roc_auc"),
        "max_per_attack_apcer": _probability(criteria.get("max_per_attack_apcer"),
                                             "criteria.max_per_attack_apcer"),
        "min_identities": _positive_int(criteria.get("min_identities"),
                                        "criteria.min_identities"),
        "min_bona_fide": _positive_int(criteria.get("min_bona_fide"),
                                       "criteria.min_bona_fide"),
        "min_attack": _positive_int(criteria.get("min_attack"),
                                    "criteria.min_attack"),
        "min_attack_types": _positive_int(criteria.get("min_attack_types"),
                                          "criteria.min_attack_types"),
    }


def check_acceptance(criteria: dict, metrics: dict, split_counts: dict) -> dict:
    """Return explicit pass/fail checks for held-out test evidence."""
    test = split_counts["test"]
    per_attack = metrics.get("per_attack") or {}
    return {
        "apcer": metrics["apcer"] <= criteria["max_apcer"],
        "bpcer": metrics["bpcer"] <= criteria["max_bpcer"],
        "acer": metrics["acer"] <= criteria["max_acer"],
        "roc_auc": (metrics.get("roc_auc") is not None
                    and metrics["roc_auc"] >= criteria["min_roc_auc"]),
        "per_attack_apcer": bool(per_attack) and all(
            entry.get("apcer") is not None
            and entry["apcer"] <= criteria["max_per_attack_apcer"]
            for entry in per_attack.values()),
        "min_identities": test["subjects"] >= criteria["min_identities"],
        "min_bona_fide": test["bona_fide"] >= criteria["min_bona_fide"],
        "min_attack": test["attack"] >= criteria["min_attack"],
        "min_attack_types": len(test["attack_types"]) >= criteria["min_attack_types"],
    }


def evaluate(dataset_manifest_path: Path | str, scores_path: Path | str, *,
             threshold_method: str = "target_bpcer",
             target_bpcer: float = 0.01,
             fixed_threshold: float | None = None,
             error_policy: str = "fail_closed",
             bootstrap_resamples: int = 1000,
             seed: int = 20261214,
             model: dict | None = None,
             criteria: dict | None = None) -> dict:
    """Run calibration-only threshold selection and one held-out test evaluation."""
    manifest_path = Path(dataset_manifest_path)
    scores_path = Path(scores_path)
    manifest, records, manifest_meta = load_dataset_manifest(manifest_path, include_meta=True)
    scores = load_scores(scores_path)
    merged = merge_scores(records, scores, error_policy=error_policy)

    for item in merged:
        if item["split"] == "calibration" and item.get("score") is None:
            raise EvaluationError("calibration samples cannot be excluded; use fail_closed")
    calibration = [item for item in merged if item["split"] == "calibration"]
    test = [item for item in merged if item["split"] == "test" and item.get("score") is not None]
    if not test:
        raise EvaluationError("no scored test samples")

    threshold = select_threshold(calibration, method=threshold_method,
                                 target_bpcer=target_bpcer,
                                 fixed_threshold=fixed_threshold)
    metrics = _rates(test, threshold["threshold"])
    split_counts = {}
    for split in SPLITS:
        subset = [item for item in merged if item["split"] == split]
        split_counts[split] = {
            "samples": len(subset),
            "bona_fide": sum(1 for item in subset if item["label"] == "bona_fide"),
            "attack": sum(1 for item in subset if item["label"] == "attack"),
            "subjects": len({item["subject_id"] for item in subset}),
            "attack_types": sorted({item["attack_type"] for item in subset
                                    if item["label"] == "attack"}),
            "inference_errors": sum(1 for item in subset if item.get("score_error")),
            "failed_closed": sum(1 for item in subset if item.get("substituted_from_error")),
            "excluded": sum(1 for item in subset if item.get("score") is None),
        }
    warnings: list[str] = []
    if manifest.get("synthetic") is True:
        warnings.append("SYNTHETIC data: metrics are a framework self-test, not PAD evidence.")
    if any(item.get("substituted_from_error") for item in merged):
        warnings.append("Inference errors were treated as attack signals (fail_closed).")
    if error_policy == "exclude" and any(item.get("score") is None for item in merged):
        warnings.append("Inference errors were excluded from metrics and reported separately.")
    if threshold["method"] == "target_bpcer" and not threshold.get("target_met"):
        warnings.append("The calibration target BPCER could not be met.")

    normalized = normalize_criteria(criteria)
    if normalized is None:
        acceptance = {
            "criteria_version": None,
            "checks": {},
            "passed": False,
            "reason": "No institutional acceptance criteria were supplied; evidence cannot pass.",
        }
    else:
        checks = check_acceptance(normalized, metrics, split_counts)
        acceptance = {
            "criteria_version": normalized["version"],
            "checks": checks,
            "passed": all(checks.values()),
        }

    inventory = _media_inventory(merged)
    if manifest_meta["training_identity_disjoint"] == "UNVERIFIED":
        warnings.append("Training identity separation is UNVERIFIED: no upstream training identity list was declared.")
    if manifest_meta["duplicate_screening"]["perceptual_near_duplicate_groups"]:
        warnings.append("Perceptual near-duplicate groups were detected; manual review is required (diagnostic only).")
    report = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _now_iso(),
        "synthetic": bool(manifest.get("synthetic") is True),
        "model": model or {},
        "software": environment_fingerprint(),
        "metric_definitions": METRIC_DEFINITIONS,
        "ci_method": CI_METHOD,
        "dataset": {
            "name": manifest["dataset"]["name"],
            "provenance": manifest["dataset"]["provenance"],
            "license": manifest["dataset"]["license"],
            "consent_documented": True,
            "identity_disjoint": True,
            "training_identity_disjoint": manifest_meta["training_identity_disjoint"],
            "manifest_sha256": sha256_file(manifest_path),
            "media_manifest_sha256": manifest["dataset"].get("media_manifest_sha256"),
            "content_inventory_sha256": (canonical_sha256(inventory) if inventory else None),
            "splits": split_counts,
        },
        "scores": {"sha256": sha256_file(scores_path), "error_policy": error_policy},
        "criteria": normalized or {},
        "acceptance": acceptance,
        "threshold": {
            "method": threshold["method"],
            "value": threshold["threshold"],
            "spoof_score": threshold["threshold"],
            "direction": "reject when spoof_score >= threshold",
            "target_bpcer": threshold.get("target_bpcer"),
            "target_met": threshold.get("target_met"),
            "runtime_threshold_binding": "UNVERIFIED",
            "runtime_binding_note": ("liveness.py uses configured PAD_REAL_THRESHOLD/PAD_FAKE_THRESHOLD, "
                                     "not this evaluated spoof-score threshold; do not bind automatically"),
        },
        "calibration_metrics": threshold["calibration"],
        "metrics": metrics,
        "confidence_intervals": {
            "apcer": wilson_interval(metrics["confusion"]["attack_accepted"], metrics["attack_samples"]),
            "bpcer": wilson_interval(metrics["confusion"]["bona_fide_rejected"],
                                     metrics["bona_fide_samples"]),
            "acer": bootstrap_interval(test, threshold["threshold"],
                                       resamples=bootstrap_resamples, seed=seed),
        },
        "subgroups": {
            field: _subgroup_metrics(test, threshold["threshold"], field)
            for field in ("lighting", "device", "distance")
        },
        "identity_disjoint": manifest_meta["identity_disjoint"],
        "duplicate_screening": manifest_meta["duplicate_screening"],
        "warnings": warnings,
    }
    return report


def write_report(report: dict, path: Path | str) -> str:
    """Write a canonical JSON report atomically and return its SHA-256."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()
    return sha256_file(path)


def verify_report(path: Path | str, expected_sha256: str) -> bool:
    """Return True only when the report exists and matches the pinned hash."""
    path = Path(path)
    if not path.is_file():
        return False
    try:
        expected = _sha(expected_sha256, "expected_sha256")
    except EvaluationError:
        return False
    return sha256_file(path) == expected
