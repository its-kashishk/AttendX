"""Frame helpers and camera adapters.

Encoding helpers for browser canvas frames plus the provider implementations from
``ml_engine.camera.provider`` (webcam, ESP32-CAM, RTSP, mock).
"""
from __future__ import annotations

import base64
import binascii

import cv2
import numpy as np

from ml_engine.camera.provider import (  # noqa: F401  (re-exported for callers)
    CameraProvider,
    ESP32Provider,
    MockProvider,
    OpenCVProvider,
    RTSPProvider,
    make_provider,
    sanitize_source,
    validate_source,
)

MAX_FRAME_BYTES = 6 * 1024 * 1024


def b64_to_cv2(b64_str: str) -> np.ndarray | None:
    """Convert a data-URL or bare base64 JPEG/PNG to a BGR array."""
    if not isinstance(b64_str, str) or not b64_str:
        return None
    if "," in b64_str:
        b64_str = b64_str.split(",", 1)[1]
    try:
        data = base64.b64decode(b64_str, validate=True)
    except (binascii.Error, ValueError):
        return None
    if not data or len(data) > MAX_FRAME_BYTES:
        return None
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return image if image is not None and image.size else None


class OpenCVCamera(OpenCVProvider):
    """Backwards-compatible alias for the old class name."""

    def __init__(self, src=0):
        super().__init__(src)


class ESP32Camera(ESP32Provider):
    """Backwards-compatible alias."""
