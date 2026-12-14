import numpy as np
import pytest

from ml_engine.anti_spoofing.liveness import LivenessDetector
from ml_engine.anti_spoofing.preprocess import (PreprocessSpec, PreprocessSpecError, crop_face,
                                                softmax, to_tensor)
from ml_engine.camera.provider import validate_source


def test_unverified_preprocessing_is_rejected_for_inference():
    with pytest.raises(PreprocessSpecError):
        PreprocessSpec.from_manifest({"input_size": 128, "verified": False})


def test_preprocessing_builds_finite_nchw_tensor_and_rgb_order():
    crop = np.zeros((64, 64, 3), dtype=np.uint8)
    crop[:, :, 0] = 10   # B
    crop[:, :, 1] = 20   # G
    crop[:, :, 2] = 30   # R
    spec = PreprocessSpec(input_size=128, layout="NCHW", color="RGB", scale=1 / 255,
                          mean=(0, 0, 0), std=(1, 1, 1))
    tensor = to_tensor(crop, spec)
    assert tensor.shape == (1, 3, 128, 128)
    assert tensor.dtype == np.float32
    assert np.isfinite(tensor).all()
    # RGB order means channel 0 is the original red plane.
    assert tensor[0, 0, 0, 0] == pytest.approx(30 / 255, rel=1e-5)


def test_crop_face_is_clamped_and_empty_is_rejected():
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    assert crop_face(frame, [-10, -10, 50, 50]).shape == (40, 40, 3)
    with pytest.raises(ValueError):
        crop_face(frame, [200, 200, 10, 10])


def test_softmax_rejects_non_finite_values():
    assert softmax(np.asarray([0.0, 0.0])).tolist() == [0.5, 0.5]
    with pytest.raises(ValueError):
        softmax(np.asarray([np.nan, 1.0]))


def test_liveness_never_upgrades_unvalidated_or_failed_pad():
    unvalidated = LivenessDetector(
        pad=lambda frame, box: {"status": "PAD_MODEL_UNVALIDATED", "validated": False,
                                "reason": "preprocessing unverified"},
    )
    result = unvalidated.predict(object(), [0, 0, 1, 1])
    assert result["status"] == "PAD_UNVALIDATED"
    assert result["status"] != "LIVE"

    failed = LivenessDetector(
        pad=lambda frame, box: {"status": "PAD_INFERENCE_ERROR", "validated": False, "reason": "nan"},
    )
    assert failed.predict(object(), [0, 0, 1, 1])["status"] == "INCONCLUSIVE"


def test_camera_validation_blocks_metadata_and_loopback(monkeypatch):
    monkeypatch.delenv("CAMERA_ALLOW_LOOPBACK", raising=False)
    monkeypatch.delenv("CAMERA_ALLOWED_HOSTS", raising=False)
    assert validate_source("rtsp", "rtsp://169.254.169.254/latest/meta-data")[0] is False
    assert validate_source("rtsp", "http://metadata.google.internal/x")[0] is False
    assert validate_source("rtsp", "rtsp://127.0.0.1:554/live")[0] is False
    assert validate_source("rtsp", "rtsp://192.168.1.50:554/live")[0] is True
    assert validate_source("esp32", "http://10.0.0.25/stream")[0] is True
    assert validate_source("rtsp", "rtsp://camera.local:70000/live")[0] is False


def test_camera_allowlist_is_enforced(monkeypatch):
    monkeypatch.setenv("CAMERA_ALLOWED_HOSTS", "camera.example.edu")
    assert validate_source("rtsp", "rtsp://camera.example.edu:554/live")[0] is True
    assert validate_source("rtsp", "rtsp://other.local:554/live")[0] is False
