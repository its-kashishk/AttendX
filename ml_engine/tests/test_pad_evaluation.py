"""Tests for the PAD evaluation framework (metrics, leakage, report pinning)."""
import hashlib
import json

import cv2
import numpy as np
import pytest

from ml_engine.anti_spoofing import evaluation


def _sample(sample_id, subject_id, split, label, score=None, attack_type=None, **condition):
    record = {
        "sample_id": sample_id,
        "subject_id": subject_id,
        "split": split,
        "label": label,
        "condition": condition,
    }
    if attack_type is not None:
        record["attack_type"] = attack_type
    if score is not None:
        record["score"] = score
    return record


def _dataset():
    samples = [
        # calibration, 4 identities
        _sample("c1", "cal-1", "calibration", "bona_fide", lighting="day"),
        _sample("c2", "cal-2", "calibration", "bona_fide", lighting="night"),
        _sample("c3", "cal-3", "calibration", "bona_fide", lighting="day"),
        _sample("c4", "cal-4", "calibration", "bona_fide", lighting="night"),
        _sample("c5", "cal-1", "calibration", "attack", attack_type="print"),
        _sample("c6", "cal-2", "calibration", "attack", attack_type="print"),
        _sample("c7", "cal-3", "calibration", "attack", attack_type="replay"),
        _sample("c8", "cal-4", "calibration", "attack", attack_type="replay"),
        # test, disjoint identities
        _sample("t1", "test-1", "test", "bona_fide", lighting="day"),
        _sample("t2", "test-2", "test", "bona_fide", lighting="night"),
        _sample("t3", "test-3", "test", "bona_fide", lighting="day"),
        _sample("t4", "test-4", "test", "bona_fide", lighting="night"),
        _sample("t5", "test-5", "test", "attack", attack_type="print"),
        _sample("t6", "test-1", "test", "attack", attack_type="print"),
        _sample("t7", "test-2", "test", "attack", attack_type="replay"),
        _sample("t8", "test-3", "test", "attack", attack_type="replay"),
        _sample("t9", "test-4", "test", "attack", attack_type="replay"),
    ]
    return {
        "schema_version": 1,
        "synthetic": True,
        "dataset": {
            "name": "unit-test set",
            "provenance": "synthetic unit-test samples; never deployment evidence",
            "license": "test-only",
            "consent_documented": True,
            "identity_disjoint": True,
        },
        "samples": samples,
    }


SCORES = {
    "c1": 0.05, "c2": 0.10, "c3": 0.20, "c4": 0.30,
    "c5": 0.70, "c6": 0.80, "c7": 0.90, "c8": 0.95,
    "t1": 0.05, "t2": 0.15, "t3": 0.25, "t4": 0.35,
    "t5": 0.60, "t6": 0.80, "t7": 0.70, "t8": 0.90, "t9": 0.95,
}


def _write(tmp_path, dataset=None, scores=None):
    dataset = dataset or _dataset()
    manifest = tmp_path / "dataset.json"
    manifest.write_text(json.dumps(dataset), encoding="utf-8")
    scores = scores or SCORES
    scores_path = tmp_path / "scores.json"
    scores_path.write_text(json.dumps({sid: {"score": value} for sid, value in scores.items()}),
                           encoding="utf-8")
    return manifest, scores_path


def test_metrics_on_known_scores_and_calibration_only_threshold(tmp_path):
    manifest, scores = _write(tmp_path)
    report = evaluation.evaluate(manifest, scores, target_bpcer=0.25,
                                 bootstrap_resamples=200, seed=1)
    # Lowest calibration score meeting BPCER <= 0.25 is 0.30.
    assert report["threshold"]["value"] == pytest.approx(0.30)
    assert report["threshold"]["target_met"] is True
    metrics = report["metrics"]
    assert metrics["apcer"] == 0.0
    assert metrics["bpcer"] == 0.25
    assert metrics["acer"] == 0.125
    assert metrics["roc_auc"] == 1.0
    assert metrics["confusion"] == {
        "bona_fide_accepted": 3,
        "bona_fide_rejected": 1,
        "attack_accepted": 0,
        "attack_rejected": 5,
    }
    assert metrics["per_attack"]["print"] == {
        "samples": 2, "accepted_as_bona_fide": 0, "apcer": 0.0,
        "apcer_ci95": metrics["per_attack"]["print"]["apcer_ci95"],
    }
    assert metrics["per_attack"]["replay"]["samples"] == 3
    assert report["identity_disjoint"]["disjoint"] is True
    assert report["dataset"]["consent_documented"] is True
    assert len(report["dataset"]["manifest_sha256"]) == 64
    assert len(report["scores"]["sha256"]) == 64
    assert report["confidence_intervals"]["apcer"] is not None


def test_test_scores_cannot_change_calibration_threshold(tmp_path):
    manifest, scores = _write(tmp_path)
    first = evaluation.evaluate(manifest, scores, target_bpcer=0.25)
    dataset = _dataset()
    changed = dict(SCORES)
    for sample in dataset["samples"]:
        if sample["split"] == "test":
            changed[sample["sample_id"]] = 1.0 - changed[sample["sample_id"]]
    # Rewrite in the same directory to keep the helper simple.
    dataset_path = tmp_path / "dataset2.json"
    dataset_path.write_text(json.dumps(dataset), encoding="utf-8")
    scores_path = tmp_path / "scores2.json"
    scores_path.write_text(json.dumps({sid: {"score": v} for sid, v in changed.items()}),
                           encoding="utf-8")
    second = evaluation.evaluate(dataset_path, scores_path, target_bpcer=0.25)
    assert second["threshold"]["value"] == first["threshold"]["value"]


def test_identity_leakage_between_splits_is_rejected(tmp_path):
    dataset = _dataset()
    dataset["samples"][-1]["subject_id"] = "cal-1"  # test subject also in calibration
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="identity leakage"):
        evaluation.evaluate(manifest, scores)


def test_missing_subject_id_is_rejected(tmp_path):
    dataset = _dataset()
    dataset["samples"][0]["subject_id"] = "   "
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="subject_id"):
        evaluation.evaluate(manifest, scores)


def test_training_identity_overlap_is_rejected_when_declared(tmp_path):
    dataset = _dataset()
    dataset["dataset"]["training_subject_ids"] = ["cal-1"]
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="training set"):
        evaluation.evaluate(manifest, scores)


def test_training_identity_disjoint_is_unverified_when_not_declared(tmp_path):
    manifest, scores = _write(tmp_path)
    report = evaluation.evaluate(manifest, scores)
    assert report["identity_disjoint"]["training_identity_disjoint"] == "UNVERIFIED"
    assert report["dataset"]["training_identity_disjoint"] == "UNVERIFIED"
    assert report["threshold"]["runtime_threshold_binding"] == "UNVERIFIED"
    assert report["duplicate_screening"]["exact_duplicates_rejected"] is True
    assert any("UNVERIFIED" in warning for warning in report["warnings"])


def test_missing_subject_id_is_rejected(tmp_path):
    dataset = _dataset()
    dataset["samples"][0]["subject_id"] = "   "
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="subject_id"):
        evaluation.evaluate(manifest, scores)


def test_training_identity_overlap_is_rejected_when_declared(tmp_path):
    dataset = _dataset()
    dataset["dataset"]["training_subject_ids"] = ["cal-1"]
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="training set"):
        evaluation.evaluate(manifest, scores)


def test_training_identity_disjoint_is_unverified_when_not_declared(tmp_path):
    manifest, scores = _write(tmp_path)
    report = evaluation.evaluate(manifest, scores)
    assert report["identity_disjoint"]["training_identity_disjoint"] == "UNVERIFIED"
    assert report["dataset"]["training_identity_disjoint"] == "UNVERIFIED"
    assert report["threshold"]["runtime_threshold_binding"] == "UNVERIFIED"
    assert report["duplicate_screening"]["exact_duplicates_rejected"] is True
    assert any("UNVERIFIED" in warning for warning in report["warnings"])


def test_missing_consent_is_rejected(tmp_path):
    dataset = _dataset()
    dataset["dataset"]["consent_documented"] = False
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="consent"):
        evaluation.evaluate(manifest, scores)


def test_missing_attack_type_is_rejected(tmp_path):
    dataset = _dataset()
    del dataset["samples"][4]["attack_type"]
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="attack_type"):
        evaluation.evaluate(manifest, scores)


def test_unknown_and_missing_scores_are_rejected(tmp_path):
    manifest, scores = _write(tmp_path)
    payload = {"c1": 0.05}
    manifest, scores = _write(tmp_path, scores=payload)
    with pytest.raises(evaluation.EvaluationError, match="no score"):
        evaluation.evaluate(manifest, scores)

    extra = dict(SCORES)
    extra["not-a-sample"] = 0.5
    manifest, scores = _write(tmp_path, scores=extra)
    with pytest.raises(evaluation.EvaluationError, match="unknown sample_id"):
        evaluation.evaluate(manifest, scores)


def test_fail_closed_errors_become_attack_signals(tmp_path):
    manifest, scores = _write(tmp_path)
    entries = {sid: {"score": value} for sid, value in SCORES.items()}
    entries["t1"] = {"error": "detector failed"}
    scores.write_text(json.dumps(entries), encoding="utf-8")
    report = evaluation.evaluate(manifest, scores, target_bpcer=0.30, error_policy="fail_closed")
    # A bona fide inference failure scores 1.0 and is rejected (BPCER increase).
    assert report["scores"]["error_policy"] == "fail_closed"
    assert any("fail_closed" in warning for warning in report["warnings"])
    assert report["dataset"]["splits"]["test"]["inference_errors"] == 1
    assert report["dataset"]["splits"]["test"]["failed_closed"] == 1


def test_exclude_policy_refuses_calibration_errors(tmp_path):
    manifest, scores = _write(tmp_path)
    entries = {sid: {"score": value} for sid, value in SCORES.items()}
    entries["c1"] = {"error": "detector failed"}
    scores.write_text(json.dumps(entries), encoding="utf-8")
    with pytest.raises(evaluation.EvaluationError, match="calibration"):
        evaluation.evaluate(manifest, scores, error_policy="exclude")


def test_all_attacks_accepted_rates_and_tied_auc(tmp_path):
    manifest, scores = _write(tmp_path)
    payload = {sid: 0.1 for sid in SCORES}  # every sample below a fixed 0.5 threshold
    scores.write_text(json.dumps(payload), encoding="utf-8")
    report = evaluation.evaluate(manifest, scores, threshold_method="fixed",
                                 fixed_threshold=0.5)
    metrics = report["metrics"]
    assert metrics["apcer"] == 1.0
    assert metrics["bpcer"] == 0.0
    assert metrics["acer"] == 0.5
    assert metrics["confusion"]["attack_accepted"] == 5
    assert metrics["confusion"]["bona_fide_accepted"] == 4
    assert metrics["roc_auc"] == 0.5
    assert report["confidence_intervals"]["apcer"] == pytest.approx([0.5655, 1.0], abs=1e-3)


def test_roc_auc_and_wilson_interval():
    assert evaluation.roc_auc([0, 0, 1, 1], [0.1, 0.4, 0.35, 0.8]) == 0.75
    assert evaluation.roc_auc([0, 0, 0, 0], [0.1, 0.2, 0.3, 0.4]) is None
    low, high = evaluation.wilson_interval(0, 10)
    assert low == 0.0 and 0.0 < high < 0.4
    assert evaluation.wilson_interval(0, 0) is None
    with pytest.raises(evaluation.EvaluationError):
        evaluation.wilson_interval(5, 4)


def test_threshold_methods_eer_and_fixed(tmp_path):
    manifest, scores = _write(tmp_path)
    report = evaluation.evaluate(manifest, scores, threshold_method="fixed",
                                 fixed_threshold=0.5)
    assert report["threshold"]["value"] == 0.5
    eer = evaluation.evaluate(manifest, scores, threshold_method="eer")
    assert 0.0 <= eer["threshold"]["value"] <= 1.0


def test_unreachable_bpcer_target_never_accepts_every_attack():
    records = [
        _sample("c1", "s1", "calibration", "bona_fide", 0.9),
        _sample("c2", "s2", "calibration", "bona_fide", 0.1),
        _sample("c3", "s1", "calibration", "attack", 0.9, attack_type="print"),
        _sample("c4", "s2", "calibration", "attack", 0.2, attack_type="print"),
    ]
    result = evaluation.select_threshold(records, target_bpcer=0.0)
    # No observed threshold yields BPCER 0.0; the highest observed score is kept
    # so that tied attacks are still rejected instead of accepting everything.
    assert result["threshold"] == pytest.approx(0.9)
    assert result["target_met"] is False
    assert result["calibration"]["apcer"] == pytest.approx(0.5)
    assert result["calibration"]["bpcer"] == pytest.approx(0.5)


def test_unreachable_target_with_high_bona_score_never_accepts_all_attacks():
    records = [
        _sample("c1", "s1", "calibration", "bona_fide", 0.99),
        _sample("c2", "s2", "calibration", "bona_fide", 0.10),
        _sample("c3", "s1", "calibration", "attack", 0.20, attack_type="print"),
        _sample("c4", "s2", "calibration", "attack", 0.30, attack_type="print"),
    ]
    result = evaluation.select_threshold(records, target_bpcer=0.0)
    assert result["threshold"] == pytest.approx(0.30)
    assert result["target_met"] is False
    assert result["calibration"]["apcer"] < 1.0


def test_report_is_canonical_and_hash_pinned(tmp_path):
    manifest, scores = _write(tmp_path)
    report = evaluation.evaluate(manifest, scores, target_bpcer=0.25)
    path = tmp_path / "report.json"
    digest = evaluation.write_report(report, path)
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
    assert evaluation.verify_report(path, digest) is True
    assert evaluation.verify_report(path, "0" * 64) is False
    path.write_text("{}\n", encoding="utf-8")
    assert evaluation.verify_report(path, digest) is False


def test_synthetic_dataset_is_flagged(tmp_path):
    dataset = _dataset()
    dataset["synthetic"] = True
    manifest, scores = _write(tmp_path, dataset)
    report = evaluation.evaluate(manifest, scores, target_bpcer=0.25)
    assert report["synthetic"] is True
    assert any("SYNTHETIC" in warning for warning in report["warnings"])


def _media_dataset(tmp_path):
    """A tiny real file inventory; each sample gets unique image bytes."""
    dataset = _dataset()
    dataset.pop("synthetic", None)
    (tmp_path / "media").mkdir(exist_ok=True)
    inventory = {}
    for index, sample in enumerate(dataset["samples"]):
        image = np.full((8, 8, 3), index + 1, dtype=np.uint8)
        path = tmp_path / "media" / f"{sample['sample_id']}.png"
        assert cv2.imwrite(str(path), image)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        sample["file"] = f"{sample['sample_id']}.png"
        sample["file_sha256"] = digest
        inventory[sample["sample_id"]] = digest
    dataset["media"] = {"root": "media"}
    dataset["dataset"]["media_manifest_sha256"] = evaluation.canonical_sha256(inventory)
    return dataset


def test_non_synthetic_dataset_requires_a_media_inventory(tmp_path):
    dataset = _dataset()
    dataset.pop("synthetic", None)
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="media.root"):
        evaluation.evaluate(manifest, scores, target_bpcer=0.25)


def test_media_inventory_is_hashed_and_reported(tmp_path):
    dataset = _media_dataset(tmp_path)
    manifest, scores = _write(tmp_path, dataset)
    report = evaluation.evaluate(manifest, scores, target_bpcer=0.25)
    assert report["dataset"]["content_inventory_sha256"] == \
        dataset["dataset"]["media_manifest_sha256"]
    assert report["dataset"]["media_manifest_sha256"] == \
        dataset["dataset"]["media_manifest_sha256"]


def test_media_path_traversal_and_remote_urls_are_rejected(tmp_path):
    dataset = _media_dataset(tmp_path)
    dataset["media"]["root"] = "../outside"
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="inside the dataset manifest directory"):
        evaluation.evaluate(manifest, scores)

    dataset = _media_dataset(tmp_path)
    dataset["media"]["root"] = "https://example.invalid/images"
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="relative directory"):
        evaluation.evaluate(manifest, scores)


def test_duplicate_image_content_is_rejected(tmp_path):
    dataset = _media_dataset(tmp_path)
    first, second = dataset["samples"][0], dataset["samples"][1]
    target = tmp_path / "media" / second["file"]
    target.write_bytes((tmp_path / "media" / first["file"]).read_bytes())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    second["file_sha256"] = digest
    inventory = {sample["sample_id"]: sample["file_sha256"] for sample in dataset["samples"]}
    dataset["dataset"]["media_manifest_sha256"] = evaluation.canonical_sha256(inventory)
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="duplicate image content"):
        evaluation.evaluate(manifest, scores)


def test_media_inventory_hash_mismatch_is_rejected(tmp_path):
    dataset = _media_dataset(tmp_path)
    dataset["dataset"]["media_manifest_sha256"] = "0" * 64
    manifest, scores = _write(tmp_path, dataset)
    with pytest.raises(evaluation.EvaluationError, match="does not match the media inventory"):
        evaluation.evaluate(manifest, scores)


def test_missing_criteria_can_never_pass(tmp_path):
    manifest, scores = _write(tmp_path)
    report = evaluation.evaluate(manifest, scores, target_bpcer=0.25)
    assert report["acceptance"]["passed"] is False
    assert report["acceptance"]["checks"] == {}
    assert "cannot pass" in report["acceptance"]["reason"]


def test_weak_attack_category_cannot_be_hidden_by_overall_metrics():
    criteria = evaluation.normalize_criteria({
        "version": "test-criteria-1",
        "max_apcer": 0.05, "max_bpcer": 0.05, "max_acer": 0.05,
        "min_roc_auc": 0.90, "max_per_attack_apcer": 0.05,
        "min_identities": 1, "min_bona_fide": 1, "min_attack": 1,
        "min_attack_types": 1,
    })
    metrics = {
        "apcer": 0.05, "bpcer": 0.0, "acer": 0.025, "roc_auc": 0.99,
        "per_attack": {"print": {"apcer": 0.0}, "replay": {"apcer": 1.0}},
    }
    split_counts = {"test": {"subjects": 10, "bona_fide": 20, "attack": 20,
                             "attack_types": ["print", "replay"]}}
    checks = evaluation.check_acceptance(criteria, metrics, split_counts)
    assert checks["apcer"] is True
    assert checks["per_attack_apcer"] is False
    assert all(checks.values()) is False


def test_threshold_direction_and_evidence_fields_are_reported(tmp_path):
    manifest, scores = _write(tmp_path)
    report = evaluation.evaluate(manifest, scores, target_bpcer=0.25)
    assert report["threshold"]["spoof_score"] == report["threshold"]["value"]
    assert "spoof_score" in report["threshold"]["direction"]
    assert report["software"]["python"]
    assert "apcer" in report["metric_definitions"]
    assert "apcer" in report["ci_method"]
