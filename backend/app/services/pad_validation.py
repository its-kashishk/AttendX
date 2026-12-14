"""Hash-bound PAD validation artifact.

A PAD model may only authorise automatic attendance when an explicit artifact
binds *all* of the following to the exact installed file:

* the model SHA-256 and size,
* the verified preprocessing spec and class mapping,
* a consented, identity-disjoint evaluation dataset manifest and scores hash,
* measured APCER/BPCER/ACER/ROC-AUC and per-attack APCER meeting criteria,
* a hashed evaluation report whose numbers match the artifact,
* a non-expired approval and an institutional authorization reference.

The validator never creates or "approves" an artifact.  With no artifact the
state is ``PAD_VALIDATION_UNAVAILABLE``; any missing, inconsistent, incomplete or
expired field yields ``PAD_VALIDATION_INVALID``.  Both keep PAD unvalidated.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import BACKEND_DIR
from ml_engine import config as ml_config
from ml_engine.anti_spoofing.evaluation import class_mapping_fingerprint
from ml_engine.anti_spoofing.preprocess import PreprocessSpec, PreprocessSpecError

SCHEMA_VERSION = 1
DEFAULT_PATH = BACKEND_DIR / "calibration" / "pad_validation.json"
MODEL_PATH = Path(ml_config.PAD_MODEL_PATH)
MANIFEST_PATH = Path(ml_config.PAD_MANIFEST_PATH)

_cache: dict = {}


def _path() -> Path:
    raw = os.getenv("PAD_VALIDATION_PATH")
    if raw:
        candidate = Path(raw).expanduser()
        return candidate if candidate.is_absolute() else (BACKEND_DIR / candidate)
    return DEFAULT_PATH


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _parse_time(value) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _verify_signature(artifact: dict, signature) -> tuple[bool, str | None]:
    key = os.getenv("PAD_VALIDATION_SIGNING_KEY")
    if not key:
        # Approval is a signed institutional act.  Without a configured key the
        # artifact cannot be authenticated, so it must not be accepted.
        return False, "PAD_VALIDATION_SIGNING_KEY must be configured to verify approval"
    if not isinstance(signature, str) or not signature:
        return False, "PAD_VALIDATION_SIGNING_KEY is configured but the artifact has no signature"
    body = {name: value for name, value in artifact.items() if name != "signature"}
    expected = hmac.new(key.encode("utf-8"), _canonical(body), hashlib.sha256).hexdigest()
    ok = hmac.compare_digest(expected, signature)
    return ok, None if ok else "artifact signature mismatch"


def _fail(state: str, code: str, reason: str, **extra) -> dict:
    return {"state": state, "valid": False, "reason_code": code, "reason": reason,
            "path": str(_path()), "artifact_sha256": None, "details": [], **extra}


def _number(value, field: str, details: list[str], *, minimum: float = 0.0,
            maximum: float = 1.0) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        details.append(f"{field} must be numeric")
        return None
    if not (minimum <= number <= maximum):
        details.append(f"{field} must be between {minimum} and {maximum}")
        return None
    return number


def _text(value, field: str, details: list[str]) -> str | None:
    if not isinstance(value, str) or not value.strip():
        details.append(f"{field} is required")
        return None
    return value.strip()


def _hex64(value, field: str, details: list[str]) -> str | None:
    text = _text(value, field, details)
    if text is None:
        return None
    text = text.lower()
    if len(text) != 64 or any(ch not in "0123456789abcdef" for ch in text):
        details.append(f"{field} must be a 64-hex SHA-256")
        return None
    return text


def _active_manifest() -> dict | None:
    try:
        payload = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    return payload if isinstance(payload, dict) else None


def status(force: bool = False) -> dict:
    """Validate the configured PAD validation artifact against the active model."""
    path = _path()
    if not path.is_file():
        return _fail("unavailable", "PAD_VALIDATION_UNAVAILABLE",
                     "No PAD validation artifact is installed; PAD remains unvalidated.")
    if not MODEL_PATH.is_file() or not MANIFEST_PATH.is_file():
        return _fail("unavailable", "PAD_VALIDATION_UNAVAILABLE",
                     "The active PAD model or manifest is missing; validation cannot be bound.")

    try:
        stat = path.stat()
        model_stat = MODEL_PATH.stat()
        cache_key = (str(path), stat.st_mtime_ns, stat.st_size,
                     str(MODEL_PATH), model_stat.st_mtime_ns, model_stat.st_size)
        if not force and _cache.get("key") == cache_key:
            return _cache["value"]
    except OSError:
        return _fail("unavailable", "PAD_VALIDATION_UNAVAILABLE",
                     "PAD validation artifact is not readable.")

    try:
        artifact = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return _fail("invalid", "PAD_VALIDATION_INVALID",
                     f"PAD validation artifact is not valid JSON: {type(exc).__name__}")
    if not isinstance(artifact, dict):
        return _fail("invalid", "PAD_VALIDATION_INVALID",
                     "PAD validation artifact must be a JSON object")

    details: list[str] = []

    def require(condition: bool, message: str) -> None:
        if not condition:
            details.append(message)

    try:
        schema_version = int(artifact.get("schema_version", 0))
    except (TypeError, ValueError):
        schema_version = 0
    require(schema_version == SCHEMA_VERSION, f"schema_version must be {SCHEMA_VERSION}")

    active = _active_manifest()
    if active is None:
        details.append("the active PAD manifest is missing or unreadable")
        active = {}

    # 1. Exact model binding, including the manifest actually in use.
    model = artifact.get("model") or {}
    model_sha = _hex64(model.get("sha256"), "model.sha256", details)
    actual_sha = _sha256_file(MODEL_PATH).lower()
    actual_size = MODEL_PATH.stat().st_size
    if model_sha is not None and model_sha != actual_sha:
        details.append("model.sha256 does not match the installed PAD artifact")
    try:
        model_size = int(model.get("size_bytes"))
    except (TypeError, ValueError):
        details.append("model.size_bytes must be an integer")
        model_size = None
    if model_size is not None and model_size != actual_size:
        details.append("model.size_bytes does not match the installed PAD artifact")
    active_artifact = active.get("artifact") or {}
    active_sha = str(active_artifact.get("sha256") or "").lower()
    if active_sha and active_sha != actual_sha:
        details.append("the active manifest artifact.sha256 does not match the installed PAD artifact")
    try:
        if active_artifact.get("size_bytes") is not None and \
                int(active_artifact["size_bytes"]) != actual_size:
            details.append("the active manifest artifact.size_bytes does not match the installed PAD artifact")
    except (TypeError, ValueError):
        details.append("the active manifest artifact.size_bytes is not an integer")

    # 2. Preprocessing and class mapping must be the verified active spec.
    active_pre = active.get("preprocessing") or {}
    artifact_pre = artifact.get("preprocessing") or {}
    require(artifact_pre.get("verified") is True, "preprocessing.verified must be true")
    require(active_pre.get("verified") is True,
            "the active manifest preprocessing is not verified")
    active_fingerprint = None
    try:
        artifact_spec = PreprocessSpec.from_manifest(artifact_pre, require_verified=True)
        active_spec = PreprocessSpec.from_manifest(active_pre, require_verified=True)
        active_fingerprint = active_spec.fingerprint
        if artifact_spec.as_dict() != active_spec.as_dict():
            details.append("preprocessing spec does not match the active verified manifest")
    except PreprocessSpecError as exc:
        details.append(f"preprocessing spec is invalid: {exc}")

    active_classes = active.get("class_mapping") or {}
    classes = artifact.get("class_mapping") or {}
    require(classes.get("verified") is True, "class_mapping.verified must be true")
    require(active_classes.get("verified") is True,
            "the active manifest class mapping is not verified")
    try:
        real_index = int(classes.get("real_class_index"))
        fake_index = int(classes.get("fake_class_index"))
    except (TypeError, ValueError):
        details.append("class_mapping indices must be integers")
    else:
        require(real_index != fake_index and {real_index, fake_index} == {0, 1},
                "class_mapping indices must be distinct values in [0, 1]")
        require(real_index == int(active_classes.get("real_class_index", -1)),
                "class_mapping.real_class_index does not match the active manifest")
        require(fake_index == int(active_classes.get("fake_class_index", -1)),
                "class_mapping.fake_class_index does not match the active manifest")
    output_kind = str(classes.get("output_kind") or "").lower()
    active_kind = str((active.get("output") or {}).get("kind") or "").lower()
    require(output_kind in {"logits", "raw", "probabilities", "probs", "softmax"},
            "class_mapping.output_kind is required")
    require(output_kind == active_kind,
            "class_mapping.output_kind does not match the active manifest")
    try:
        active_class_fingerprint = class_mapping_fingerprint({
            "real_class_index": active_classes.get("real_class_index"),
            "fake_class_index": active_classes.get("fake_class_index"),
            "output_kind": active_kind,
        })
    except (KeyError, TypeError, ValueError):
        active_class_fingerprint = None
        details.append("the active manifest class mapping cannot be fingerprinted")

    # 3. Dataset provenance, consent and identity isolation.
    criteria = artifact.get("criteria") or {}
    minimums = {}
    for field in ("min_identities", "min_bona_fide", "min_attack", "min_attack_types"):
        try:
            minimum = int(criteria.get(field))
        except (TypeError, ValueError):
            details.append(f"criteria.{field} must be a positive integer")
            minimum = None
        else:
            if minimum < 1:
                details.append(f"criteria.{field} must be a positive integer")
                minimum = None
        minimums[field] = minimum
    dataset = artifact.get("dataset") or {}
    _text(dataset.get("provenance"), "dataset.provenance", details)
    require(dataset.get("consent_documented") is True,
            "dataset.consent_documented must be true")
    require(dataset.get("identity_disjoint") is True,
            "dataset.identity_disjoint must be true")
    for field in ("identities", "bona_fide_samples", "attack_samples"):
        try:
            value = int(dataset.get(field, 0))
        except (TypeError, ValueError):
            value = 0
        require(value > 0, f"dataset.{field} must be a positive integer")
    attack_types = dataset.get("attack_types")
    require(isinstance(attack_types, list) and bool(attack_types),
            "dataset.attack_types must be a non-empty list")
    manifest_sha = _hex64(dataset.get("manifest_sha256"), "dataset.manifest_sha256", details)
    scores_sha = _hex64(dataset.get("scores_sha256"), "dataset.scores_sha256", details)
    try:
        dataset_identities = int(dataset.get("identities", 0))
    except (TypeError, ValueError):
        dataset_identities = 0
    if minimums.get("min_identities") is not None:
        require(dataset_identities >= minimums["min_identities"],
                "dataset.identities does not meet criteria.min_identities")
    if minimums.get("min_attack_types") is not None:
        require(isinstance(attack_types, list)
                and len(attack_types) >= minimums["min_attack_types"],
                "dataset.attack_types does not meet criteria.min_attack_types")

    # 4. Threshold, criteria and complete evaluation.
    threshold = artifact.get("threshold") or {}
    threshold_value = _number(threshold.get("spoof_score"), "threshold.spoof_score", details)
    _text(threshold.get("selection_method"), "threshold.selection_method", details)
    _number(threshold.get("target_bpcer"), "threshold.target_bpcer", details)

    criteria_version = _text(criteria.get("version"), "criteria.version", details)
    max_apcer = _number(criteria.get("max_apcer"), "criteria.max_apcer", details)
    max_bpcer = _number(criteria.get("max_bpcer"), "criteria.max_bpcer", details)
    max_acer = _number(criteria.get("max_acer"), "criteria.max_acer", details)
    min_auc = _number(criteria.get("min_roc_auc"), "criteria.min_roc_auc", details)
    max_per_attack = _number(criteria.get("max_per_attack_apcer"),
                             "criteria.max_per_attack_apcer", details)

    evaluation = artifact.get("evaluation") or {}
    require(evaluation.get("completed") is True, "evaluation.completed must be true")
    evaluated_at = _parse_time(evaluation.get("evaluated_at"))
    require(evaluated_at is not None,
            "evaluation.evaluated_at must be an ISO-8601 timestamp")
    samples = evaluation.get("samples") or {}
    try:
        eval_bona = int(samples.get("bona_fide", 0))
        eval_attack = int(samples.get("attack", 0))
    except (TypeError, ValueError):
        eval_bona = eval_attack = 0
    require(eval_bona > 0 and eval_attack > 0,
            "evaluation.samples must contain positive bona_fide and attack counts")
    try:
        dataset_bona = int(dataset.get("bona_fide_samples", 0))
        dataset_attack = int(dataset.get("attack_samples", 0))
    except (TypeError, ValueError):
        dataset_bona = dataset_attack = 0
    require(dataset_bona == eval_bona and dataset_attack == eval_attack,
            "dataset bona_fide/attack counts do not match evaluation.samples")
    if minimums.get("min_bona_fide") is not None:
        require(eval_bona >= minimums["min_bona_fide"],
                "evaluation.samples.bona_fide does not meet criteria.min_bona_fide")
    if minimums.get("min_attack") is not None:
        require(eval_attack >= minimums["min_attack"],
                "evaluation.samples.attack does not meet criteria.min_attack")

    metrics = artifact.get("metrics") or {}
    apcer = _number(metrics.get("apcer"), "metrics.apcer", details)
    bpcer = _number(metrics.get("bpcer"), "metrics.bpcer", details)
    acer = _number(metrics.get("acer"), "metrics.acer", details)
    auc = _number(metrics.get("roc_auc"), "metrics.roc_auc", details)
    per_attack = metrics.get("per_attack")
    require(isinstance(per_attack, dict) and bool(per_attack),
            "metrics.per_attack must be a non-empty object")
    if isinstance(per_attack, dict):
        for name, entry in per_attack.items():
            if not isinstance(entry, dict):
                details.append(f"metrics.per_attack.{name} must be an object")
                continue
            attack_apcer = _number(entry.get("apcer"),
                                   f"metrics.per_attack.{name}.apcer", details)
            if attack_apcer is not None and max_per_attack is not None:
                require(attack_apcer <= max_per_attack,
                        f"per-attack APCER for {name} does not meet criteria.max_per_attack_apcer")
    for name in (attack_types if isinstance(attack_types, list) else []):
        if not isinstance(per_attack, dict) or name not in per_attack:
            details.append(f"metrics.per_attack.{name} is missing")
    if None not in (apcer, bpcer, acer, auc, max_apcer, max_bpcer, max_acer, min_auc):
        require(apcer <= max_apcer, "APCER does not meet criteria.max_apcer")
        require(bpcer <= max_bpcer, "BPCER does not meet criteria.max_bpcer")
        require(acer <= max_acer, "ACER does not meet criteria.max_acer")
        require(auc >= min_auc, "ROC-AUC does not meet criteria.min_roc_auc")

    # 5. Hashed report must exist, match and contain the same numbers.
    report = evaluation.get("report") or {}
    report_path = report.get("path")
    report_sha = _hex64(report.get("sha256"), "evaluation.report.sha256", details)
    report_data = None
    if not isinstance(report_path, str) or not report_path.strip():
        details.append("evaluation.report.path is required")
    else:
        candidate = (path.parent / report_path).resolve()
        try:
            candidate.relative_to(path.parent.resolve())
        except ValueError:
            details.append("evaluation.report.path must stay inside the calibration directory")
        else:
            if not candidate.is_file():
                details.append("evaluation report file is missing")
            elif report_sha is not None and _sha256_file(candidate).lower() != report_sha:
                details.append("evaluation report checksum does not match")
            else:
                try:
                    report_data = json.loads(candidate.read_text(encoding="utf-8"))
                except Exception as exc:  # noqa: BLE001
                    details.append(f"evaluation report is not valid JSON: {type(exc).__name__}")
    if isinstance(report_data, dict):
        require(report_data.get("synthetic") is False,
                "evaluation report is synthetic; it is not deployment evidence")
        report_model_data = report_data.get("model") or {}
        report_model = report_model_data.get("sha256")
        require(str(report_model or "").lower() == actual_sha,
                "evaluation report model hash does not match the installed artifact")
        report_pre_fingerprint = (report_model_data.get("preprocessing") or {}).get("fingerprint")
        if active_fingerprint is not None:
            require(str(report_pre_fingerprint or "") == active_fingerprint,
                    "evaluation report preprocessing fingerprint does not match the active manifest")
        report_class_fingerprint = (report_model_data.get("class_mapping") or {}).get("fingerprint")
        if active_class_fingerprint is not None:
            require(str(report_class_fingerprint or "") == active_class_fingerprint,
                    "evaluation report class-mapping fingerprint does not match the active manifest")
        for field in ("software", "metric_definitions", "ci_method"):
            require(isinstance(report_data.get(field), dict) and bool(report_data.get(field)),
                    f"evaluation report {field} is required")
        report_acceptance = report_data.get("acceptance") or {}
        require(report_acceptance.get("passed") is True,
                "evaluation report acceptance checks did not pass")
        require(str(report_acceptance.get("criteria_version") or "") == str(criteria_version or ""),
                "evaluation report criteria version does not match the artifact")
        report_dataset = report_data.get("dataset") or {}
        require(report_dataset.get("consent_documented") is True,
                "evaluation report does not record dataset consent")
        require(report_dataset.get("identity_disjoint") is True,
                "evaluation report does not record identity-disjoint splits")
        if manifest_sha is not None:
            require(str(report_dataset.get("manifest_sha256") or "").lower() == manifest_sha,
                    "evaluation report dataset manifest hash does not match")
        report_scores_data = report_data.get("scores") or {}
        if scores_sha is not None:
            report_scores = report_scores_data.get("sha256")
            require(str(report_scores or "").lower() == scores_sha,
                    "evaluation report scores hash does not match")
        require(str(report_scores_data.get("error_policy") or "") == "fail_closed",
                "evaluation report must use the fail_closed error policy")
        report_metrics = report_data.get("metrics") or {}
        for field, value in (("apcer", apcer), ("bpcer", bpcer),
                             ("acer", acer), ("roc_auc", auc)):
            if value is None:
                continue
            try:
                reported = float(report_metrics.get(field))
            except (TypeError, ValueError):
                details.append(f"evaluation report metrics.{field} is missing")
                continue
            require(abs(reported - value) <= 1e-8,
                    f"evaluation report metrics.{field} does not match the artifact")
        if isinstance(per_attack, dict):
            report_per_attack = report_metrics.get("per_attack") or {}
            for name, entry in per_attack.items():
                if not isinstance(entry, dict):
                    continue
                try:
                    reported = float((report_per_attack.get(name) or {}).get("apcer"))
                except (TypeError, ValueError):
                    details.append(f"evaluation report per_attack.{name} is missing")
                    continue
                require(abs(reported - float(entry.get("apcer", -1))) <= 1e-8,
                        f"evaluation report per_attack.{name} does not match the artifact")
        if threshold_value is not None:
            report_threshold = report_data.get("threshold") or {}
            try:
                reported_threshold = float(report_threshold.get("value"))
            except (TypeError, ValueError):
                details.append("evaluation report threshold.value is missing")
            else:
                require(abs(reported_threshold - threshold_value) <= 1e-8,
                        "evaluation report threshold does not match the artifact")
                require(str(report_threshold.get("method") or "")
                        == str(threshold.get("selection_method") or ""),
                        "evaluation report threshold method does not match the artifact")
                require("spoof" in str(report_threshold.get("direction") or "").lower(),
                        "evaluation report threshold direction is not documented as spoof-score")
                if str(threshold.get("selection_method") or "") == "target_bpcer":
                    require(report_threshold.get("target_met") is True,
                            "evaluation report did not meet the declared BPCER target")
        report_counts = (report_data.get("metrics") or {}).get("samples")
        try:
            require(int(report_counts) == eval_bona + eval_attack,
                    "evaluation report sample count does not match evaluation.samples")
        except (TypeError, ValueError):
            details.append("evaluation report metrics.samples is missing")
        report_test = (((report_data.get("dataset") or {}).get("splits") or {})
                       .get("test") or {})
        try:
            require(int(report_test.get("bona_fide", -1)) == eval_bona,
                    "evaluation report test bona_fide count does not match")
            require(int(report_test.get("attack", -1)) == eval_attack,
                    "evaluation report test attack count does not match")
            require(int(report_test.get("subjects", -1)) == dataset_identities,
                    "evaluation report test subject count does not match")
            require(sorted(report_test.get("attack_types") or [])
                    == sorted(attack_types if isinstance(attack_types, list) else []),
                    "evaluation report attack types do not match")
        except (TypeError, ValueError):
            details.append("evaluation report test split counts are malformed")

    # 6. Approval window and explicit institutional authorization.
    approval = artifact.get("approval") or {}
    require(approval.get("approved") is True, "approval.approved must be true")
    _text(approval.get("approved_by"), "approval.approved_by", details)
    approved_at = _parse_time(approval.get("approved_at"))
    valid_until = _parse_time(approval.get("valid_until"))
    require(approved_at is not None, "approval.approved_at must be an ISO-8601 timestamp")
    require(valid_until is not None, "approval.valid_until must be an ISO-8601 timestamp")
    if approved_at and valid_until:
        require(valid_until > approved_at, "approval.valid_until must be after approved_at")
        require(valid_until > _utcnow(), "PAD validation approval has expired")

    authorization = artifact.get("authorization") or {}
    _text(authorization.get("authorized_by"), "authorization.authorized_by", details)
    _text(authorization.get("role"), "authorization.role", details)
    _text(authorization.get("reference"), "authorization.reference", details)

    signature_ok, signature_reason = _verify_signature(artifact, artifact.get("signature"))
    require(signature_ok, signature_reason or "artifact signature is invalid")

    artifact_sha = _sha256_file(path)
    if details:
        result = _fail("invalid", "PAD_VALIDATION_INVALID",
                       "PAD validation artifact failed integrity checks.",
                       artifact_sha256=artifact_sha)
        result["details"] = details[:30]
        _cache.update({"key": cache_key, "value": result})
        return result

    result = {
        "state": "valid",
        "valid": True,
        "reason_code": "PAD_VALIDATION_VALID",
        "reason": "PAD model, preprocessing, evaluation and approval are bound and valid.",
        "path": str(path),
        "artifact_sha256": artifact_sha,
        "model": {"sha256": actual_sha, "size_bytes": actual_size},
        "metrics": {"apcer": apcer, "bpcer": bpcer, "acer": acer, "roc_auc": auc,
                    "per_attack": per_attack},
        "threshold": {"spoof_score": threshold_value,
                      "selection_method": threshold.get("selection_method"),
                      "target_bpcer": threshold.get("target_bpcer")},
        "approval": {"approved_by": approval.get("approved_by"),
                     "approved_at": approval.get("approved_at"),
                     "valid_until": approval.get("valid_until")},
        "authorization": {"authorized_by": authorization.get("authorized_by"),
                          "role": authorization.get("role"),
                          "reference": authorization.get("reference")},
        "details": [],
    }
    _cache.update({"key": cache_key, "value": result})
    return result


def reset() -> None:
    """Test helper: clear the cached validation result."""
    _cache.clear()
