"""Genuine-model pipeline tests.

These tests use the real YuNet/SFace ONNX files shipped in ``ml_engine/checkpoints``.
They never accept a random/fallback embedding as a template.
"""
import numpy as np
import pytest

from ml_engine import config
from ml_engine.alignment.aligner import REFERENCE_112, FaceAligner
from ml_engine.anti_spoofing.liveness import LivenessDetector
from ml_engine.camera.provider import (MockProvider, make_provider, sanitize_source,
                                       validate_source)
from ml_engine.detection.detector import FaceDetector
from ml_engine.embeddings.embedder import FaceEmbedder
from ml_engine.errors import ModelUnavailableError
from ml_engine.pipeline import FacePipeline
from ml_engine.recognition.matcher import IdentityMatcher


def _unit(vector):
    v = np.asarray(vector, dtype=np.float32)
    return v / np.linalg.norm(v)


def test_genuine_models_load_with_expected_versions():
    detector, embedder = FaceDetector(), FaceEmbedder()
    assert detector.is_available and embedder.is_available
    assert detector.model_version == config.YUNET_VERSION
    assert embedder.model_version == config.SFACE_VERSION
    pipeline = FacePipeline()
    status = pipeline.model_status()
    assert status["status"] == "ready"
    assert status["genuine_models"] is True
    assert status["embedding_dim"] == 128


def test_embedding_is_128d_unit_length_and_deterministic():
    embedder = FaceEmbedder()
    crop = np.random.default_rng(7).integers(0, 255, (112, 112, 3), dtype=np.uint8)
    first, second = embedder.generate(crop), embedder.generate(crop)
    assert first.shape == (128,)
    assert abs(float(np.linalg.norm(first)) - 1.0) < 1e-5
    assert np.allclose(first, second)
    assert embedder.validate(first)


def test_missing_model_fails_closed_without_fallback(tmp_path):
    missing = FaceEmbedder(model_path=tmp_path / "absent.onnx")
    assert not missing.is_available
    with pytest.raises(ModelUnavailableError):
        missing.generate(np.zeros((112, 112, 3), dtype=np.uint8))
    status = missing.status()
    assert status["state"] == "unavailable"
    assert status["error"]

    pipeline = FacePipeline()
    pipeline.embedder = missing
    assert pipeline.is_ready is False
    assert pipeline.model_status()["status"] == "model_unavailable"


def test_aligner_rejects_missing_and_rotated_landmarks():
    aligner = FaceAligner()
    ok, reason, _ = aligner.validate(None)
    assert not ok and reason
    assert aligner.align(np.zeros((200, 200, 3), dtype=np.uint8), None) is None

    rotated = REFERENCE_112.copy()
    rotated[:, 0], rotated[:, 1] = rotated[:, 1].copy(), rotated[:, 0].copy()
    roll_ok, _, _ = aligner.validate(rotated)
    assert roll_ok is False


def test_alignment_produces_sface_crop_size():
    aligner = FaceAligner()
    aligned = aligner.align(np.full((200, 200, 3), 128, dtype=np.uint8), REFERENCE_112)
    assert aligned is not None and aligned.shape == (112, 112, 3)


def test_matcher_rejects_near_tie_as_ambiguous():
    matcher = IdentityMatcher(threshold=0.5, ambiguity_margin=0.05)
    query = _unit([1.0, 0.0, 0.0])
    gallery = {"student_1": [query], "student_2": [_unit([0.99, 0.141, 0.0])]}
    result = matcher.match(query, gallery)
    assert result["status"] == "ambiguous"
    assert result["best_candidate"] == "student_1"


def test_matcher_rejects_below_threshold_as_unknown():
    matcher = IdentityMatcher(threshold=0.9)
    query = _unit([0.0, 0.0, 1.0])
    result = matcher.match(query, {"student_1": [_unit([1.0, 0.0, 0.0])]})
    assert result["status"] == "unknown"
    assert result["identity_key"] is None


def test_matcher_uses_best_template_per_identity():
    matcher = IdentityMatcher(threshold=0.5, ambiguity_margin=0.01)
    query = _unit([1.0, 0.0, 0.0])
    gallery = {"student_1": [_unit([0.0, 1.0, 0.0]), query]}
    result = matcher.match(query, gallery)
    assert result["status"] == "recognized"
    assert result["identity_key"] == "student_1"


def test_liveness_never_returns_live_without_validated_pad():
    assert LivenessDetector().predict(object(), [0, 0, 1, 1])["status"] == "PAD_UNAVAILABLE"

    unvalidated = LivenessDetector(
        pad=lambda frame, box: {"status": "PAD_SCORE_UNVALIDATED",
                                "bona_fide_score": 0.99, "spoof_score": 0.01,
                                "validated": False},
        pad_status=lambda: {"validated": False, "state": "configured_unvalidated"},
    )
    result = unvalidated.predict(object(), [0, 0, 1, 1])
    assert result["status"] == "PAD_UNVALIDATED"
    assert result["status"] != "LIVE"


def test_pipeline_reports_pad_unvalidated_and_no_auto_attendance():
    status = FacePipeline().model_status()
    assert status["liveness_validated"] is False
    assert status["automatic_attendance_enabled"] is False
    assert status["pad"]["validated"] is False


def test_blank_frame_has_no_faces():
    result = FacePipeline().process_frame(np.zeros((240, 320, 3), dtype=np.uint8), {})
    assert result["status"] == "no_face"
    assert result["face_count"] == 0


def test_invalid_base64_is_reported_not_faked():
    result = FacePipeline().process_base64("not-an-image", {})
    assert result["status"] == "invalid_image"
    assert result["identity_key"] is None


def test_mock_camera_provider_and_source_validation():
    provider = MockProvider(64, 48)
    assert provider.open()
    frame = provider.read()
    assert frame is not None and frame.shape == (48, 64, 3)
    assert provider.status()["warning"]
    provider.release()

    assert make_provider("mock", "mock").kind == "mock"
    assert validate_source("webcam", "0")[0]
    assert not validate_source("webcam", "front-camera")[0]
    assert not validate_source("rtsp", "file:///etc/passwd")[0]
    assert sanitize_source("rtsp://user:secret@camera.local:554/live") == \
        "rtsp://camera.local:554/live"
