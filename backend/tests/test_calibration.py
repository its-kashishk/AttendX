import hashlib
import hmac
import json
from datetime import datetime, timedelta

import pytest

from app.services import calibration
from ml_engine import config as ml_config


def _write_artifact(tmp_path, **overrides):
    report = tmp_path / "evaluation.json"
    report.write_text(json.dumps({"rows": [], "note": "test report"}), encoding="utf-8")
    artifact = {
        "schema_version": 1,
        "model": {"version": ml_config.SFACE_VERSION, "sha256": ml_config.SFACE_SHA256,
                  "embedding_dim": ml_config.EMBEDDING_DIM},
        "threshold": 0.42,
        "dataset": {"provenance": "consented test set", "consent_documented": True,
                    "identity_disjoint": True, "identities": 25, "genuine_pairs": 500,
                    "impostor_pairs": 2000},
        "metrics": {"far": 0.01, "frr": 0.04, "genuine_acceptance_rate": 0.96,
                    "wrong_identity_acceptance_rate": 0.01,
                    "roc": [{"threshold": 0.36, "far": 0.02, "frr": 0.03},
                            {"threshold": 0.42, "far": 0.01, "frr": 0.04}]},
        "criteria": {"max_far": 0.02, "max_frr": 0.05},
        "evaluation_report": {"path": "evaluation.json", "sha256": hashlib.sha256(report.read_bytes()).hexdigest()},
        "approval": {"approved": True, "approved_by": "Test Approver",
                     "approved_at": (datetime.utcnow() - timedelta(days=1)).isoformat(),
                     "valid_until": (datetime.utcnow() + timedelta(days=30)).isoformat()},
    }
    artifact.update(overrides)
    path = tmp_path / "recognition_calibration.json"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    return path, artifact


@pytest.fixture(autouse=True)
def _clear():
    calibration.reset()
    yield
    calibration.reset()


def test_missing_artifact_blocks_automatic_attendance(monkeypatch, tmp_path):
    monkeypatch.setattr(calibration, "_path", lambda: tmp_path / "absent.json")
    result = calibration.status(threshold=0.42, force=True)
    assert result["valid"] is False
    assert result["reason_code"] == "CALIBRATION_UNAVAILABLE"


def test_valid_artifact_binds_model_threshold_and_report(monkeypatch, tmp_path):
    path, _ = _write_artifact(tmp_path)
    monkeypatch.setattr(calibration, "_path", lambda: path)
    result = calibration.status(threshold=0.42, force=True)
    assert result["valid"] is True, result
    assert result["reason_code"] == "CALIBRATION_VALID"
    assert result["metrics"]["far"] == pytest.approx(0.01)
    assert len(result["artifact_sha256"]) == 64


def test_threshold_change_invalidates_artifact(monkeypatch, tmp_path):
    path, _ = _write_artifact(tmp_path)
    monkeypatch.setattr(calibration, "_path", lambda: path)
    result = calibration.status(threshold=0.5, force=True)
    assert result["valid"] is False
    assert result["reason_code"] == "CALIBRATION_INVALID"
    assert any("threshold" in item for item in result["details"])


def test_tampered_report_is_rejected(monkeypatch, tmp_path):
    path, _ = _write_artifact(tmp_path)
    (tmp_path / "evaluation.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(calibration, "_path", lambda: path)
    result = calibration.status(threshold=0.42, force=True)
    assert result["valid"] is False
    assert any("checksum" in item for item in result["details"])


def test_expired_approval_is_rejected(monkeypatch, tmp_path):
    path, artifact = _write_artifact(tmp_path)
    artifact["approval"]["approved_at"] = (datetime.utcnow() - timedelta(days=60)).isoformat()
    artifact["approval"]["valid_until"] = (datetime.utcnow() - timedelta(days=1)).isoformat()
    path.write_text(json.dumps(artifact), encoding="utf-8")
    monkeypatch.setattr(calibration, "_path", lambda: path)
    result = calibration.status(threshold=0.42, force=True)
    assert result["valid"] is False
    assert any("expired" in item for item in result["details"])


def test_optional_hmac_signature(monkeypatch, tmp_path):
    path, artifact = _write_artifact(tmp_path)
    key = "test-signing-key"
    body = json.dumps(artifact, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    artifact["signature"] = hmac.new(key.encode(), body, hashlib.sha256).hexdigest()
    path.write_text(json.dumps(artifact), encoding="utf-8")
    monkeypatch.setattr(calibration, "_path", lambda: path)
    monkeypatch.setenv("CALIBRATION_SIGNING_KEY", key)
    assert calibration.status(threshold=0.42, force=True)["valid"] is True

    artifact["metrics"]["far"] = 0.0
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = calibration.status(threshold=0.42, force=True)
    assert result["valid"] is False
    assert any("signature" in item for item in result["details"])
