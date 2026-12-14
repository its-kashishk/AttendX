"""Camera provider probing (webcam, ESP32-CAM, RTSP/HTTP, mock).

The backend never runs recognition inside the camera.  A provider only delivers
frames; ``probe`` opens the source briefly, reads one frame and reports health so
an administrator can validate an ESP32-CAM or CCTV URL before a session.  No
frame is stored or returned.
"""
from __future__ import annotations

from fastapi import HTTPException

from ml_engine.camera.provider import make_provider, sanitize_source, validate_source

SUPPORTED = [
    {"kind": "webcam", "source": "camera index, e.g. 0", "description": "Local USB/laptop camera"},
    {"kind": "esp32", "source": "http://esp32-cam.local/stream", "description": "ESP32-CAM MJPEG/HTTP stream"},
    {"kind": "rtsp", "source": "rtsp://camera.local:554/stream", "description": "Authorised CCTV stream"},
    {"kind": "mock", "source": "mock", "description": "Synthetic test source (never a real camera)"},
]


def providers() -> list[dict]:
    return SUPPORTED


def probe(kind: str, source: str) -> dict:
    ok, reason = validate_source(kind, str(source))
    if not ok:
        raise HTTPException(422, reason)
    try:
        provider = make_provider(kind, source)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    opened = provider.open()
    frame = provider.read() if opened else None
    status = provider.status()
    provider.release()
    return {
        "kind": provider.kind,
        "source": sanitize_source(str(source)),
        "opened": opened,
        "frame_received": frame is not None,
        "frame_size": [int(frame.shape[1]), int(frame.shape[0])] if frame is not None else None,
        "status": status,
        "message": ("Camera is reachable." if frame is not None else
                    "Camera could not be opened or returned no frame; check the URL, credentials and network."),
    }
