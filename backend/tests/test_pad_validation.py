"""Strict PAD validation artifact tests (binding, approval, fail-closed)."""
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from app.services import pad_validation
from ml_engine.anti_spoofing.evaluation import class_mapping_fingerprint
from ml_engine.anti_spoofing.preprocess import PreprocessSpec


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _active_fingerprints():
    manifest = json.loads(pad_validation.MANIFEST_PATH.read_text(encoding="utf-8"))
    spec = PreprocessSpec.from_manifest(manifest["preprocessing"], require_verified=True)
    mapping = dict(manifest["class_mapping"])
    mapping["output_kind"] = (manifest.get("output") or {}).get("kind")
    return spec.fingerprint, class_mapping_fingerprint(mapping)


def _iso(delta_days):
    return (datetime.now(timezone.utc) + timedelta(days=delta_days)).replace(microsecond=0).isoformat()


def _report(model_sha, manifest_sha, scores_sha, **overrides):
    pre_fp, class_fp = _active_fingerprints()
    report = {
        "synthetic": False,
        "model": {"sha256": model_sha,
                  "preprocessing": {"fingerprint": pre_fp},
                  "class_mapping": {"fingerprint": class_fp}},
        "software": {"python": "3.12"},
        "metric_definitions": {"apcer": "attack accepted / attacks"},
        "ci_method": {"apcer": "Wilson"},
        "acceptance": {"passed": True, "criteria_version": "test-criteria-1",
                       "checks": {"apcer": True}},
        "dataset": {
            "consent_documented": True,
            "identity_disjoint": True,
            "manifest_sha256": manifest_sha,
            "scores_sha256": scores_sha,
            "splits": {"test": {"bona_fide": 5, "attack": 5, "subjects": 10,
                                "attack_types": ["print", "replay"]}},
        },
        "scores": {"sha256": scores_sha, "error_policy": "fail_closed"},
        "metrics": {"apcer": 0.01, "bpcer": 0.02, "acer": 0.015, "roc_auc": 0.99,
                    "samples": 10,
                    "per_attack": {"print": {"apcer": 0.0}, "replay": {"apcer": 0.02}}},
        "threshold": {"value": 0.5, "method": "target_bpcer", "target_met": True,
                      "direction": "reject when spoof_score >= threshold"},
    }
    report.update(overrides)
    return report


def _artifact(tmp_path, **overrides):
    model_sha = _sha(pad_validation.MODEL_PATH)
    size = pad_validation.MODEL_PATH.stat().st_size
    manifest_sha = "a" * 64
    scores_sha = "b" * 64
    report = _report(model_sha, manifest_sha, scores_sha)
    report_path = tmp_path / "pad_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    manifest = json.loads(pad_validation.MANIFEST_PATH.read_text(encoding="utf-8"))
    artifact = {
        "schema_version": 1,
        "model": {"sha256": model_sha, "size_bytes": size},
        "preprocessing": dict(manifest["preprocessing"]),
        "class_mapping": {"real_class_index": 0, "fake_class_index": 1,
                          "verified": True, "output_kind": "logits"},
        "dataset": {
            "provenance": "consented evaluation set, identity-disjoint",
            "consent_documented": True,
            "identity_disjoint": True,
            "identities": 10,
            "bona_fide_samples": 5,
            "attack_samples": 5,
            "attack_types": ["print", "replay"],
            "manifest_sha256": manifest_sha,
            "scores_sha256": scores_sha,
        },
        "threshold": {"spoof_score": 0.5, "selection_method": "target_bpcer",
                      "target_bpcer": 0.01},
        "criteria": {"version": "test-criteria-1",
                     "max_apcer": 0.05, "max_bpcer": 0.05, "max_acer": 0.05,
                     "min_roc_auc": 0.90, "max_per_attack_apcer": 0.05,
                     "min_identities": 1, "min_bona_fide": 1,
                     "min_attack": 1, "min_attack_types": 1},
        "evaluation": {
            "completed": True,
            "evaluated_at": _iso(-2),
            "samples": {"bona_fide": 5, "attack": 5},
            "report": {"path": report_path.name, "sha256": _sha(report_path)},
        },
        "metrics": {"apcer": 0.01, "bpcer": 0.02, "acer": 0.015, "roc_auc": 0.99,
                    "per_attack": {"print": {"apcer": 0.0}, "replay": {"apcer": 0.02}}},
        "approval": {"approved": True, "approved_by": "Test Approver",
                     "approved_at": _iso(-1), "valid_until": _iso(30)},
        "authorization": {"authorized_by": "Test Dean", "role": "Principal",
                          "reference": "AUTH-2026-001"},
    }
    artifact.update(overrides)
    key = os.getenv("PAD_VALIDATION_SIGNING_KEY")
    if key:
        body = {name: value for name, value in artifact.items() if name != "signature"}
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=False).encode("utf-8")
        artifact["signature"] = hmac.new(key.encode("utf-8"), canonical,
                                         hashlib.sha256).hexdigest()
    path = tmp_path / "pad_validation.json"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    return path, artifact


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    monkeypatch.setenv("PAD_VALIDATION_SIGNING_KEY", "test-pad-signing-key")
    pad_validation.reset()
    yield
    pad_validation.reset()


def _status(monkeypatch, path):
    monkeypatch.setattr(pad_validation, "_path", lambda: path)
    return pad_validation.status(force=True)


def test_missing_artifact_keeps_pad_unvalidated(monkeypatch, tmp_path):
    result = _status(monkeypatch, tmp_path / "absent.json")
    assert result["valid"] is False
    assert result["reason_code"] == "PAD_VALIDATION_UNAVAILABLE"


def test_valid_artifact_binds_model_evaluation_and_approval(monkeypatch, tmp_path):
    path, _ = _artifact(tmp_path)
    result = _status(monkeypatch, path)
    assert result["valid"] is True, result["details"]
    assert result["reason_code"] == "PAD_VALIDATION_VALID"
    assert result["model"]["sha256"] == _sha(pad_validation.MODEL_PATH)
    assert result["metrics"]["apcer"] == 0.01
    assert result["authorization"]["reference"] == "AUTH-2026-001"


def test_model_hash_or_size_mismatch_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["model"] = {"sha256": "0" * 64, "size_bytes": 1}
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert result["reason_code"] == "PAD_VALIDATION_INVALID"
    assert any("model.sha256" in item for item in result["details"])
    assert any("model.size_bytes" in item for item in result["details"])


def test_expired_approval_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["approval"]["approved_at"] = _iso(-60)
    artifact["approval"]["valid_until"] = _iso(-1)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("expired" in item for item in result["details"])


def test_missing_authorization_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["authorization"] = {"authorized_by": "", "role": "", "reference": ""}
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("authorization." in item for item in result["details"])


def test_missing_named_approver_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["approval"]["approved_by"] = ""
    artifact["approval"]["approved_at"] = ""
    artifact["approval"]["valid_until"] = ""
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("approval.approved_by" in item for item in result["details"])


def test_missing_authorization_reference_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["authorization"]["reference"] = ""
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("authorization.reference" in item for item in result["details"])


def test_unverified_preprocessing_or_mapping_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["preprocessing"]["verified"] = False
    artifact["class_mapping"]["verified"] = False
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("preprocessing.verified" in item for item in result["details"])
    assert any("class_mapping.verified" in item for item in result["details"])


def test_preprocessing_must_match_active_manifest(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["preprocessing"]["color"] = "BGR"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("preprocessing spec does not match" in item for item in result["details"])


def test_synthetic_report_is_not_deployment_evidence(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["synthetic"] = True
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    artifact["evaluation"]["report"]["sha256"] = _sha(report_path)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("synthetic" in item for item in result["details"])


def test_tampered_report_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report_path.write_text("{}\n", encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("checksum" in item for item in result["details"])


def test_incomplete_evaluation_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["evaluation"]["completed"] = False
    artifact["metrics"]["per_attack"].pop("replay")
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("evaluation.completed" in item for item in result["details"])
    assert any("per_attack.replay" in item for item in result["details"])


def test_metrics_must_match_the_pinned_report(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["metrics"]["apcer"] = 0.0  # report says 0.01
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("metrics.apcer" in item for item in result["details"])


def test_report_path_cannot_escape_calibration_directory(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["evaluation"]["report"]["path"] = "../escape.json"
    (tmp_path.parent / "escape.json").write_text("{}", encoding="utf-8")
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("inside the calibration directory" in item for item in result["details"])


def test_signature_is_enforced_when_a_key_is_configured(monkeypatch, tmp_path):
    monkeypatch.delenv("PAD_VALIDATION_SIGNING_KEY", raising=False)
    path, artifact = _artifact(tmp_path)
    key = "test-pad-signing-key"
    monkeypatch.setenv("PAD_VALIDATION_SIGNING_KEY", key)

    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("no signature" in item for item in result["details"])

    body = {name: value for name, value in artifact.items() if name != "signature"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False).encode("utf-8")
    artifact["signature"] = hmac.new(key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    path.write_text(json.dumps(artifact), encoding="utf-8")
    assert _status(monkeypatch, path)["valid"] is True

    artifact["metrics"]["apcer"] = 0.03
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("signature mismatch" in item for item in result["details"])


def test_missing_signing_key_rejects_even_a_signed_artifact(monkeypatch, tmp_path):
    path, _ = _artifact(tmp_path)
    monkeypatch.delenv("PAD_VALIDATION_SIGNING_KEY", raising=False)
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("must be configured" in item for item in result["details"])


def test_fail_closed_on_unreadable_artifact(monkeypatch, tmp_path):
    path = tmp_path / "pad_validation.json"
    path.write_text("not json", encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert result["reason_code"] == "PAD_VALIDATION_INVALID"


def test_example_template_is_never_valid(monkeypatch):
    template = pad_validation.DEFAULT_PATH.with_name("pad_validation.example.json")
    result = _status(monkeypatch, template)
    assert result["valid"] is False
    assert result["reason_code"] == "PAD_VALIDATION_INVALID"
    assert result["details"]


def test_missing_criteria_version_or_minimums_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    for field in ("version", "max_per_attack_apcer", "min_identities",
                  "min_bona_fide", "min_attack", "min_attack_types"):
        artifact["criteria"].pop(field)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    for field in ("version", "max_per_attack_apcer", "min_identities",
                  "min_bona_fide", "min_attack", "min_attack_types"):
        assert any(field in item for item in result["details"])


def test_weak_attack_category_fails_even_when_overall_metrics_pass(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    artifact["metrics"]["per_attack"]["replay"]["apcer"] = 0.90
    report["metrics"]["per_attack"]["replay"]["apcer"] = 0.90
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    artifact["evaluation"]["report"]["sha256"] = _sha(report_path)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("per-attack APCER for replay" in item for item in result["details"])


def test_failed_report_acceptance_cannot_be_approved(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["acceptance"]["passed"] = False
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    artifact["evaluation"]["report"]["sha256"] = _sha(report_path)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("acceptance checks did not pass" in item for item in result["details"])


def test_report_preprocessing_fingerprint_must_match(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["model"]["preprocessing"]["fingerprint"] = "0" * 64
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    artifact["evaluation"]["report"]["sha256"] = _sha(report_path)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("preprocessing fingerprint" in item for item in result["details"])


def test_report_class_mapping_fingerprint_must_match(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["model"]["class_mapping"]["fingerprint"] = "f" * 64
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    artifact["evaluation"]["report"]["sha256"] = _sha(report_path)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("class-mapping fingerprint" in item for item in result["details"])


def test_threshold_method_mismatch_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["threshold"]["method"] = "eer"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    artifact["evaluation"]["report"]["sha256"] = _sha(report_path)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("threshold method" in item for item in result["details"])


def test_threshold_direction_mismatch_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["threshold"]["direction"] = "accept when real_score >= threshold"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    artifact["evaluation"]["report"]["sha256"] = _sha(report_path)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("direction" in item for item in result["details"])


def test_target_not_met_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["threshold"]["target_met"] = False
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    artifact["evaluation"]["report"]["sha256"] = _sha(report_path)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("target" in item.lower() for item in result["details"])


def test_exclude_error_policy_report_is_rejected(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    report_path = tmp_path / artifact["evaluation"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["scores"]["error_policy"] = "exclude"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    artifact["evaluation"]["report"]["sha256"] = _sha(report_path)
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("fail_closed" in item for item in result["details"])


def test_insufficient_evidence_cannot_meet_minimum_counts(monkeypatch, tmp_path):
    path, artifact = _artifact(tmp_path)
    artifact["criteria"]["min_identities"] = 11
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = _status(monkeypatch, path)
    assert result["valid"] is False
    assert any("criteria.min_identities" in item for item in result["details"])
