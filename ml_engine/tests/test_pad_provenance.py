"""Provenance evidence: the installed PAD artifact must match the release record.

These tests never download anything.  They compare the local model checksum and
size with the recorded GitHub release metadata and, when an independently
downloaded copy happens to exist, with that copy too.  The network-dependent
part is skipped when no download is present.
"""
import hashlib
import json
import os
from pathlib import Path

import pytest

from ml_engine import config

RECORD_PATH = Path(config.PROJECT_ROOT) / "docs" / "provenance" / "facenox_v1.0.0.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@pytest.fixture(scope="module")
def record():
    return json.loads(RECORD_PATH.read_text(encoding="utf-8"))


def _asset(record, name):
    return next(asset for asset in record["assets"] if asset["name"] == name)


def test_release_identity_is_recorded(record):
    repository = record["repository"]
    assert repository["url"] == "https://github.com/facenox/face-antispoof-onnx"
    assert repository["tag"] == "v1.0.0"
    assert repository["tag_commit"] == "b3beb74c546b0bbf98bfe361c7ef0a94832509eb"
    assert repository["license"] == "Apache-2.0"
    assert repository["release_metadata_url"].endswith("/releases/tags/v1.0.0")


def test_local_model_matches_the_recorded_release_asset(record):
    asset = _asset(record, "best_model.onnx")
    model = Path(config.PAD_MODEL_PATH)
    assert model.is_file()
    assert model.stat().st_size == asset["size_bytes"] == 1912594
    assert _sha256(model) == asset["sha256"]
    assert _sha256(model) == record["verification"]["attendai_copy_sha256"]
    assert record["verification"]["hash_equal"] is True
    assert record["verification"]["size_equal"] is True


def test_manifest_pins_the_same_artifact(record):
    manifest = json.loads(Path(config.PAD_MANIFEST_PATH).read_text(encoding="utf-8"))
    asset = _asset(record, "best_model.onnx")
    assert manifest["artifact"]["sha256"] == asset["sha256"]
    assert manifest["artifact"]["size_bytes"] == asset["size_bytes"]
    assert manifest["provenance"]["status"] == "VERIFIED"
    assert manifest["provenance"]["commit"] == record["repository"]["tag_commit"]


def test_every_recorded_digest_is_a_sha256(record):
    for asset in record["assets"]:
        digest = asset["sha256"]
        assert len(digest) == 64
        assert all(character in "0123456789abcdef" for character in digest)
        assert asset["size_bytes"] > 0
    assert _asset(record, "best_model_quantized.onnx")["used_by_attendai"] is False
    assert _asset(record, "best_model.onnx")["used_by_attendai"] is True


def test_provenance_is_not_accuracy_evidence(record):
    assert record["limitations"]
    assert any("not a local evaluation" in item for item in record["limitations"])
    assert any("unvalidated" in item for item in record["limitations"])


def test_independent_download_is_compared_only_when_present(record):
    candidate = os.getenv("PAD_UPSTREAM_DOWNLOAD")
    if not candidate:
        pytest.skip("no independent download path supplied (PAD_UPSTREAM_DOWNLOAD)")
    path = Path(candidate)
    if not path.is_file():
        pytest.skip("independent download path does not exist")
    asset = _asset(record, "best_model.onnx")
    assert path.stat().st_size == asset["size_bytes"]
    assert _sha256(path) == asset["sha256"]
