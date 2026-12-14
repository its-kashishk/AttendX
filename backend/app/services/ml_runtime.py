"""Single shared face pipeline for the whole backend (enrollment, recognition, CCTV).

The pipeline is constructed once and reused.  Its PAD policy is wired to the
backend adapter so model health, scores and the "validated" state are reported
consistently everywhere.

Fail-closed rule: when YuNet/SFace are missing, ``model_status()`` reports
``model_unavailable`` and every operation that would create a fingerprint or an
attendance record raises HTTP 503.  There is no fallback embedder.
"""
import threading

from fastapi import HTTPException

_lock = threading.Lock()
_pipeline = None


def get_pipeline():
    global _pipeline
    with _lock:
        if _pipeline is None:
            from app.services import anti_spoofing
            from ml_engine.pipeline import FacePipeline

            _pipeline = FacePipeline(pad=anti_spoofing.inspect_face,
                                     pad_status=anti_spoofing.status)
        return _pipeline


def model_status() -> dict:
    return get_pipeline().model_status()


def require_genuine_model():
    pipeline = get_pipeline()
    if not pipeline.is_ready:
        status = pipeline.model_status()
        raise HTTPException(503, detail={"code": "model_unavailable", "message": status["message"]})
    return pipeline


def reset_pipeline() -> None:
    """Test helper: drop the shared instance so a new configuration is read."""
    global _pipeline
    with _lock:
        _pipeline = None
