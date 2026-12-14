"""Recognition calibration artifacts and their integrity checks.

Automatic attendance must never run on an uncalibrated threshold.  A calibration
artifact is a JSON file that binds a threshold to the exact recognition model
(YuNet/SFace versions and SFace checksum), an identity-disjoint evaluation
dataset, measured FAR/FRR/ROC results, a hashed evaluation report and an
explicit approval window.

This module validates the artifact and returns a status object.  It does not
create or "approve" one: that requires a real, consented evaluation run, which
is not part of this repository.  With no artifact, the status is
``CALIBRATION_UNAVAILABLE`` and the eligibility gate refuses automatic
attendance.  Manual and faculty-approved CCTV attendance are unaffected.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import BACKEND_DIR, get_settings
from ml_engine import config as ml_config

SCHEMA_VERSION = 1
DEFAULT_PATH = BACKEND_DIR / "calibration" / "recognition_calibration.json"

_cache: dict = {}


def _path() -> Path:
    raw = os.getenv("RECOGNITION_CALIBRATION_PATH") or get_settings().RECOGNITION_CALIBRATION_PATH
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_absolute() else (BACKEND_DIR / candidate)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _as_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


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


def _fail(state: str, code: str, reason: str, **extra) -> dict:
    return {"state": state, "valid": False, "reason_code": code, "reason": reason,
            "path": str(_path()), "artifact_sha256": None, "details": [], **extra}


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _verify_signature(artifact: dict, signature) -> tuple[bool, str | None]:
    key = os.getenv("CALIBRATION_SIGNING_KEY")
    if not key:
        return True, None
    if not isinstance(signature, str) or not signature:
        return False, "CALIBRATION_SIGNING_KEY is configured but the artifact has no signature"
    body = {key_: value for key_, value in artifact.items() if key_ != "signature"}
    expected = hmac.new(key.encode("utf-8"), _canonical(body), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature), None if hmac.compare_digest(expected, signature) else "artifact signature mismatch"


def status(threshold: float | None = None, force: bool = False) -> dict:
    """Validate the configured artifact for the active model/threshold."""
    settings = get_settings()
    if threshold is None:
        threshold = settings.RECOGNITION_THRESHOLD
    path = _path()
    if not path.is_file():
        return _fail("unavailable", "CALIBRATION_UNAVAILABLE",
                     "No recognition calibration artifact is installed; automatic attendance is disabled.")

    try:
        stat = path.stat()
        cache_key = (str(path), stat.st_mtime_ns, stat.st_size, round(float(threshold), 9))
        if not force and _cache.get("key") == cache_key:
            return _cache["value"]
    except OSError:
        return _fail("unavailable", "CALIBRATION_UNAVAILABLE", "Calibration artifact is not readable.")

    try:
        artifact = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - report exact failure class
        return _fail("invalid", "CALIBRATION_INVALID", f"Calibration artifact is not valid JSON: {type(exc).__name__}")
    if not isinstance(artifact, dict):
        return _fail("invalid", "CALIBRATION_INVALID", "Calibration artifact must be a JSON object")

    details: list[str] = []

    def missing(condition: bool, message: str) -> None:
        if not condition:
            details.append(message)

    missing(_as_int(artifact.get("schema_version")) == SCHEMA_VERSION,
            f"schema_version must be {SCHEMA_VERSION}")

    model = artifact.get("model") or {}
    missing(model.get("version") == ml_config.SFACE_VERSION,
            "artifact is not bound to the active SFace model version")
    missing(str(model.get("sha256") or "").lower() == ml_config.SFACE_SHA256.lower(),
            "artifact is not bound to the active SFace checksum")
    missing(_as_int(model.get("embedding_dim")) == ml_config.EMBEDDING_DIM,
            f"artifact embedding_dim must be {ml_config.EMBEDDING_DIM}")
    try:
        artifact_threshold = float(artifact.get("threshold"))
    except (TypeError, ValueError):
        artifact_threshold = float("nan")
    missing(abs(artifact_threshold - float(threshold)) <= 1e-6,
            f"artifact threshold {artifact_threshold!r} does not match the active threshold {threshold!r}")

    dataset = artifact.get("dataset") or {}
    missing(bool(str(dataset.get("provenance") or "").strip()), "dataset provenance is required")
    missing(dataset.get("consent_documented") is True, "dataset consent_documented must be true")
    missing(dataset.get("identity_disjoint") is True, "dataset identity_disjoint must be true")
    for field in ("identities", "genuine_pairs", "impostor_pairs"):
        try:
            missing(int(dataset.get(field, 0)) > 0, f"dataset {field} must be a positive integer")
        except (TypeError, ValueError):
            missing(False, f"dataset {field} must be a positive integer")

    metrics = artifact.get("metrics") or {}
    criteria = artifact.get("criteria") or {}
    numeric = {}
    for field in ("far", "frr", "genuine_acceptance_rate", "wrong_identity_acceptance_rate"):
        try:
            value = float(metrics.get(field))
        except (TypeError, ValueError):
            missing(False, f"metrics.{field} must be numeric")
            continue
        if not 0.0 <= value <= 1.0:
            missing(False, f"metrics.{field} must be between 0 and 1")
        numeric[field] = value
    roc = metrics.get("roc")
    missing(isinstance(roc, list) and len(roc) >= 2, "metrics.roc must contain at least two operating points")
    if isinstance(roc, list):
        for index, point in enumerate(roc):
            if not isinstance(point, dict):
                missing(False, f"metrics.roc[{index}] must be an object")
                continue
            try:
                missing(0.0 <= float(point["threshold"]) <= 1.0,
                        f"metrics.roc[{index}].threshold must be between 0 and 1")
                missing(0.0 <= float(point["far"]) <= 1.0, f"metrics.roc[{index}].far must be between 0 and 1")
                missing(0.0 <= float(point["frr"]) <= 1.0, f"metrics.roc[{index}].frr must be between 0 and 1")
            except (KeyError, TypeError, ValueError):
                missing(False, f"metrics.roc[{index}] must contain numeric threshold/far/frr")

    if numeric:
        try:
            missing(numeric["far"] <= float(criteria["max_far"]), "FAR does not meet the documented acceptance criterion")
        except (KeyError, TypeError, ValueError):
            missing(False, "criteria.max_far is required")
        try:
            missing(numeric["frr"] <= float(criteria["max_frr"]), "FRR does not meet the documented acceptance criterion")
        except (KeyError, TypeError, ValueError):
            missing(False, "criteria.max_frr is required")

    report = artifact.get("evaluation_report") or {}
    report_path = report.get("path")
    report_sha = str(report.get("sha256") or "").lower()
    if not isinstance(report_path, str) or not report_path.strip():
        missing(False, "evaluation_report.path is required")
    elif len(report_sha) != 64:
        missing(False, "evaluation_report.sha256 must be a 64-hex checksum")
    else:
        candidate = (path.parent / report_path).resolve()
        try:
            candidate.relative_to(path.parent.resolve())
        except ValueError:
            missing(False, "evaluation_report.path must stay inside the calibration directory")
        else:
            if not candidate.is_file():
                missing(False, "evaluation_report file is missing")
            elif _sha256_file(candidate).lower() != report_sha:
                missing(False, "evaluation_report checksum does not match")

    approval = artifact.get("approval") or {}
    missing(approval.get("approved") is True, "approval.approved must be true")
    missing(bool(str(approval.get("approved_by") or "").strip()), "approval.approved_by is required")
    approved_at = _parse_time(approval.get("approved_at"))
    valid_until = _parse_time(approval.get("valid_until"))
    missing(approved_at is not None, "approval.approved_at must be an ISO-8601 timestamp")
    missing(valid_until is not None, "approval.valid_until must be an ISO-8601 timestamp")
    if approved_at and valid_until:
        missing(valid_until > approved_at, "approval.valid_until must be after approved_at")
        missing(valid_until > _utcnow(), "calibration approval has expired")

    signature_ok, signature_reason = _verify_signature(artifact, artifact.get("signature"))
    missing(signature_ok, signature_reason or "artifact signature is invalid")

    artifact_sha = _sha256_file(path)
    if details:
        result = _fail("invalid", "CALIBRATION_INVALID",
                       "Calibration artifact failed integrity checks.", artifact_sha256=artifact_sha)
        result["details"] = details[:20]
        _cache.update({"key": cache_key, "value": result})
        return result

    result = {
        "state": "valid",
        "valid": True,
        "reason_code": "CALIBRATION_VALID",
        "reason": "Calibration artifact is bound to the active model, threshold and report.",
        "path": str(path),
        "artifact_sha256": artifact_sha,
        "threshold": artifact_threshold,
        "model": {"version": model.get("version"), "sha256": model.get("sha256"),
                  "embedding_dim": model.get("embedding_dim")},
        "metrics": numeric,
        "approval": {"approved_by": approval.get("approved_by"), "approved_at": approval.get("approved_at"),
                     "valid_until": approval.get("valid_until")},
        "details": [],
    }
    _cache.update({"key": cache_key, "value": result})
    return result


def reset() -> None:
    """Test helper: clear the cached validation result."""
    _cache.clear()
