import hashlib
import json

import numpy as np
import pytest

from app.services import anti_spoofing

REAL_MODEL = anti_spoofing.MODEL_PATH


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    anti_spoofing.reset()
    monkeypatch.setattr(anti_spoofing, "MODEL_PATH", REAL_MODEL)
    monkeypatch.setattr(anti_spoofing, "MANIFEST_PATH", REAL_MODEL.with_suffix(".onnx.json"))
    yield
    anti_spoofing.reset()


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _manifest(sha=None, verified=True, real_index=1, fake_index=0, kind="logits"):
    return {
        "schema_version": 1,
        "artifact": {"sha256": sha or _sha(REAL_MODEL)},
        "input": {"name": "input", "shape": [1, 3, 128, 128]},
        "output": {"name": "output", "shape": [1, 2], "kind": kind},
        "preprocessing": {"input_size": 128, "layout": "NCHW", "color": "BGR",
                          "scale": 1 / 255, "mean": [0, 0, 0], "std": [1, 1, 1],
                          "verified": verified},
        "class_mapping": {"real_class_index": real_index, "fake_class_index": fake_index,
                          "verified": verified},
        "provenance": {"status": "UNKNOWN"}, "evaluation": {"accepted": False},
        "deployment": {"approved": False},
    }


def test_pad_is_explicitly_unavailable_without_weights_and_manifest(monkeypatch, tmp_path):
    monkeypatch.setattr(anti_spoofing, "MODEL_PATH", tmp_path / "missing.onnx")
    monkeypatch.setattr(anti_spoofing, "MANIFEST_PATH", tmp_path / "missing.json")
    result = anti_spoofing.inspect_face(None, [0, 0, 1, 1])
    assert result["status"] == "PAD_MODEL_UNAVAILABLE"
    assert result["validated"] is False
    assert anti_spoofing.status()["validated"] is False


def test_shipped_artifact_loads_but_stays_unvalidated():
    status = anti_spoofing.status()
    assert status["sha256_match"] is True
    assert status["state"] == "configured_unvalidated"
    assert status["validated"] is False
    # Provenance, preprocessing and class mapping are now verified against the
    # FaceNox v1.0.0 release.  Evaluation and deployment approval are not.
    assert status["preprocessing_verified"] is True
    assert status["class_mapping_verified"] is True
    assert status["evaluation_accepted"] is False
    assert status["deployment_approved"] is False
    assert status["provenance_status"] == "VERIFIED"
    assert status["pad_validation"]["valid"] is False
    assert status["io"]["input"]["shape"] == [1, 3, 128, 128]
    assert status["io"]["output"]["shape"] == [1, 2]

    # Genuine inference is allowed for advisory demonstration because integrity/
    # preprocessing/class mapping are verified, but the result is NOT validated.
    result = anti_spoofing.inspect_face(np.zeros((100, 100, 3), dtype=np.uint8), [10, 10, 40, 40])
    assert result["status"] == "PAD_SCORE_UNVALIDATED"
    assert result["validated"] is False
    assert "bona_fide_score" in result and "spoof_score" in result
    assert 0.0 <= float(result["bona_fide_score"]) <= 1.0
    assert 0.0 <= float(result["spoof_score"]) <= 1.0
    assert abs((float(result["bona_fide_score"]) + float(result["spoof_score"])) - 1.0) < 1e-3
    assert result["evaluation_accepted"] is False
    assert result["deployment_approved"] is False
    assert "advisory" in result["message"].lower()
    assert "not" in result["message"].lower()


def test_checksum_mismatch_refuses_to_load(tmp_path, monkeypatch):
    manifest = tmp_path / "pad.json"
    manifest.write_text(json.dumps(_manifest(sha="0" * 64)), encoding="utf-8")
    monkeypatch.setattr(anti_spoofing, "MANIFEST_PATH", manifest)
    result = anti_spoofing.inspect_face(np.zeros((64, 64, 3), dtype=np.uint8), [4, 4, 40, 40])
    assert result["status"] == "PAD_MODEL_UNAVAILABLE"
    assert "checksum mismatch" in result["reason"]


class FakeSession:
    def __init__(self, output):
        self.output = np.asarray(output, dtype=np.float32)

    def run(self, names, feeds):
        assert "input" in feeds and feeds["input"].shape == (1, 3, 128, 128)
        assert feeds["input"].dtype == np.float32
        return [self.output]


def _install_fake(monkeypatch, tmp_path, output, **kwargs):
    manifest = _manifest(**kwargs)
    # These tests exercise output interpretation, so the evaluation gate is
    # opened; ``validated`` stays False because no deployment/validation
    # artifact exists.
    manifest["evaluation"] = {"accepted": True}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(anti_spoofing, "MANIFEST_PATH", path)
    anti_spoofing._manifest = manifest
    anti_spoofing._session = FakeSession(output)
    anti_spoofing._checked_signature = (str(anti_spoofing.MODEL_PATH), str(path))


def test_verified_manifest_returns_unvalidated_advisory_scores(monkeypatch, tmp_path):
    _install_fake(monkeypatch, tmp_path, [[0.1, 2.0]])
    result = anti_spoofing.inspect_face(np.zeros((64, 64, 3), dtype=np.uint8), [4, 4, 40, 40])
    assert result["status"] == "PAD_SCORE_UNVALIDATED"
    assert result["validated"] is False
    assert result["bona_fide_score"] > result["spoof_score"]
    assert result["raw_output"] == [0.1, 2.0]


def test_probability_output_is_validated(monkeypatch, tmp_path):
    _install_fake(monkeypatch, tmp_path, [[0.25, 0.75]], kind="probabilities")
    result = anti_spoofing.inspect_face(np.zeros((64, 64, 3), dtype=np.uint8), [4, 4, 40, 40])
    assert result["status"] == "PAD_SCORE_UNVALIDATED"
    assert result["bona_fide_score"] == pytest.approx(0.75)


def test_bad_outputs_never_become_scores(monkeypatch, tmp_path):
    _install_fake(monkeypatch, tmp_path, [[float("nan"), 1.0]])
    assert anti_spoofing.inspect_face(np.zeros((64, 64, 3), dtype=np.uint8), [4, 4, 40, 40])["status"] == \
        "PAD_INFERENCE_ERROR"

    _install_fake(monkeypatch, tmp_path, [[0.2, 0.3, 0.5]])
    assert anti_spoofing.inspect_face(np.zeros((64, 64, 3), dtype=np.uint8), [4, 4, 40, 40])["status"] == \
        "PAD_INFERENCE_ERROR"

    _install_fake(monkeypatch, tmp_path, [[0.9, 0.9]], kind="probabilities")
    assert anti_spoofing.inspect_face(np.zeros((64, 64, 3), dtype=np.uint8), [4, 4, 40, 40])["status"] == \
        "PAD_INFERENCE_ERROR"

    _install_fake(monkeypatch, tmp_path, [[0.2, 0.8]], real_index=0, fake_index=0)
    assert anti_spoofing.inspect_face(np.zeros((64, 64, 3), dtype=np.uint8), [4, 4, 40, 40])["status"] == \
        "PAD_INFERENCE_ERROR"


def _install_approved(monkeypatch, tmp_path):
    manifest = _manifest()
    manifest["evaluation"] = {"accepted": True}
    manifest["deployment"] = {"approved": True}
    manifest["provenance"] = {"status": "VERIFIED"}
    manifest["_graph"] = {"input": {"name": "input", "type": "tensor(float)",
                                    "shape": [1, 3, 128, 128]},
                          "output": {"name": "output", "type": "tensor(float)",
                                     "shape": [1, 2]}}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(anti_spoofing, "MANIFEST_PATH", path)
    anti_spoofing._manifest = manifest
    anti_spoofing._session = FakeSession([[0.1, 2.0]])
    anti_spoofing._checked_signature = (str(anti_spoofing.MODEL_PATH), str(path))
    return manifest


def test_manifest_approval_flags_alone_never_validate(monkeypatch, tmp_path):
    _install_approved(monkeypatch, tmp_path)
    monkeypatch.setattr(anti_spoofing, "_validation_summary", lambda: {
        "state": "unavailable", "valid": False,
        "reason_code": "PAD_VALIDATION_UNAVAILABLE", "reason": "missing", "path": None})
    status = anti_spoofing.status()
    assert status["state"] == "configured_unvalidated"
    assert status["validated"] is False
    assert status["evaluation_accepted"] is True
    assert status["deployment_approved"] is True


def test_valid_hash_bound_validation_artifact_is_required(monkeypatch, tmp_path):
    _install_approved(monkeypatch, tmp_path)
    monkeypatch.setattr(anti_spoofing, "_validation_summary", lambda: {
        "state": "valid", "valid": True, "reason_code": "PAD_VALIDATION_VALID",
        "reason": "bound", "path": "pad_validation.json"})
    status = anti_spoofing.status()
    assert status["state"] == "validated"
    assert status["validated"] is True
