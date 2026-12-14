"""Modular camera providers.

The recognition service consumes frames from any provider; the provider is only
responsible for delivering BGR frames and reporting health.  ESP32-CAM and CCTV
devices therefore never run recognition models themselves.

Supported sources:

* ``webcam``      — local USB/laptop camera index (OpenCV)
* ``esp32``       — ESP32-CAM HTTP/MJPEG stream URL
* ``rtsp``        — authorised CCTV RTSP/HTTP stream
* ``mock``        — deterministic synthetic frames for tests/demo only (clearly labelled)
"""
from __future__ import annotations

import ipaddress
import os
import re
import time
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit, urlunsplit

import cv2
import numpy as np


def sanitize_source(source: str) -> str:
    """Remove userinfo (credentials) from a URL before it is shown or logged."""
    try:
        parts = urlsplit(source)
        if parts.scheme and parts.hostname:
            host = parts.hostname
            if parts.port:
                host = f"{host}:{parts.port}"
            return urlunsplit((parts.scheme, host, parts.path, "", ""))
    except ValueError:
        pass
    return re.sub(r"//[^/@]+@", "//", source)


# Cloud metadata endpoints are never legitimate camera sources.  They are
# blocked explicitly in addition to the link-local check below.
BLOCKED_HOSTNAMES = {
    "metadata", "metadata.google.internal", "metadata.azure.internal",
    "instance-data", "instance-data.ec2.internal",
}
BLOCKED_IPS = {
    ipaddress.ip_address("169.254.169.254"),   # AWS/GCP/Azure IMDS
    ipaddress.ip_address("100.100.100.200"),   # Alibaba Cloud metadata
    ipaddress.ip_address("fd00:ec2::254"),     # AWS IPv6 IMDS
}


def _allowed_hosts() -> set[str]:
    raw = os.getenv("CAMERA_ALLOWED_HOSTS", "").strip()
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def _host_is_blocked(host: str) -> str | None:
    lowered = host.strip().lower().rstrip(".")
    if lowered in BLOCKED_HOSTNAMES:
        return "cloud metadata endpoints are not permitted"
    try:
        address = ipaddress.ip_address(lowered)
    except ValueError:
        return None
    if address in BLOCKED_IPS:
        return "cloud metadata endpoints are not permitted"
    if (address.is_link_local or address.is_unspecified or address.is_multicast
            or address.is_reserved):
        return "link-local, unspecified, multicast and reserved addresses are not permitted"
    if address.is_loopback and os.getenv("CAMERA_ALLOW_LOOPBACK", "0") not in {"1", "true", "yes"}:
        return "loopback camera URLs are disabled (set CAMERA_ALLOW_LOOPBACK=1 only for local testing)"
    return None


def validate_source(kind: str, source: str) -> tuple[bool, str | None]:
    kind = (kind or "").lower()
    if kind == "webcam":
        if not re.fullmatch(r"\d{1,2}", str(source).strip()):
            return False, "webcam source must be a camera index such as 0"
        return True, None
    if kind in {"esp32", "rtsp"}:
        parts = urlsplit(str(source).strip())
        if parts.scheme not in {"http", "https", "rtsp", "rtsps", "rtmp"}:
            return False, "stream URL must start with http://, https://, rtsp://, rtsps:// or rtmp://"
        if not parts.hostname:
            return False, "stream URL has no host"
        try:
            port = parts.port
        except ValueError:
            return False, "stream URL has an invalid port"
        if port is not None and not 1 <= port <= 65535:
            return False, "stream URL port must be between 1 and 65535"
        blocked = _host_is_blocked(parts.hostname)
        if blocked:
            return False, blocked
        allowed = _allowed_hosts()
        if allowed and parts.hostname.strip().lower().rstrip(".") not in allowed:
            return False, "camera host is not in CAMERA_ALLOWED_HOSTS"
        return True, None
    if kind == "mock":
        return True, None
    return False, f"unknown camera kind '{kind}'"


@dataclass
class CameraStatus:
    kind: str
    source: str
    opened: bool
    last_error: str | None = None
    frames_read: int = 0
    reconnects: int = 0
    last_frame_at: float | None = None

    def as_dict(self) -> dict:
        return {
            "kind": self.kind,
            "source": sanitize_source(self.source),
            "opened": self.opened,
            "last_error": self.last_error,
            "frames_read": self.frames_read,
            "reconnects": self.reconnects,
            "last_frame_at": self.last_frame_at,
        }


class CameraProvider(Protocol):
    kind: str
    source: str

    def open(self) -> bool: ...
    def read(self) -> np.ndarray | None: ...
    def release(self) -> None: ...
    def status(self) -> dict: ...


def _env_ms(name: str, default: int) -> int:
    try:
        return max(1000, min(int(os.getenv(name, default)), 60_000))
    except (TypeError, ValueError):
        return default


class OpenCVProvider:
    kind = "webcam"
    reconnect_backoff_seconds = 1.0
    open_timeout_ms = _env_ms("CAMERA_OPEN_TIMEOUT_MS", 5000)
    read_timeout_ms = _env_ms("CAMERA_READ_TIMEOUT_MS", 5000)

    def __init__(self, source: str | int = 0):
        self.source = str(source)
        self._cap: cv2.VideoCapture | None = None
        self._last_open_attempt = 0.0
        self._state = CameraStatus(kind=self.kind, source=self.source, opened=False)

    def open(self) -> bool:
        self.release()
        self._last_open_attempt = time.time()
        source = int(self.source) if self.source.isdigit() else self.source
        cap = None
        if not str(self.source).isdigit():
            # Network streams get bounded open/read attempts so a dead or hostile
            # endpoint cannot pin a request thread indefinitely.
            params = [
                int(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC), self.open_timeout_ms,
                int(cv2.CAP_PROP_READ_TIMEOUT_MSEC), self.read_timeout_ms,
            ]
            try:
                cap = cv2.VideoCapture(source, cv2.CAP_FFMPEG, params)
            except Exception:
                cap = None
        if cap is None:
            cap = cv2.VideoCapture(source)
        if not cap.isOpened():
            cap.release()
            self._state.opened = False
            self._state.last_error = "camera could not be opened"
            return False
        self._cap = cap
        self._state.opened = True
        self._state.last_error = None
        return True

    def read(self) -> np.ndarray | None:
        if self._cap is None and time.time() - self._last_open_attempt >= self.reconnect_backoff_seconds:
            self._state.reconnects += 1
            self.open()
        if self._cap is None:
            return None
        ok, frame = self._cap.read()
        if not ok or frame is None:
            self._state.last_error = "frame read failed"
            self._cap.release()
            self._cap = None
            return None
        self._state.frames_read += 1
        self._state.last_frame_at = time.time()
        return frame

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self._state.opened = False

    def status(self) -> dict:
        return self._state.as_dict()


class ESP32Provider(OpenCVProvider):
    kind = "esp32"

    def __init__(self, stream_url: str):
        ok, reason = validate_source(self.kind, stream_url)
        if not ok:
            raise ValueError(reason)
        super().__init__(stream_url)


class RTSPProvider(OpenCVProvider):
    kind = "rtsp"

    def __init__(self, stream_url: str):
        ok, reason = validate_source(self.kind, stream_url)
        if not ok:
            raise ValueError(reason)
        super().__init__(stream_url)


class MockProvider:
    """Synthetic frames for adapter tests.  Never presented as a real camera."""

    kind = "mock"

    def __init__(self, width: int = 640, height: int = 480):
        self.source = "mock"
        self.width, self.height = width, height
        self._state = CameraStatus(kind=self.kind, source=self.source, opened=False)
        self._frame = 0

    def open(self) -> bool:
        self._state.opened = True
        return True

    def read(self) -> np.ndarray | None:
        if not self._state.opened:
            return None
        self._frame += 1
        frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        x = (self._frame * 7) % max(self.width - 80, 1)
        cv2.rectangle(frame, (x, 160), (x + 80, 320), (180, 180, 180), -1)
        cv2.putText(frame, "MOCK CAMERA", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 200, 255), 2)
        self._state.frames_read += 1
        self._state.last_frame_at = time.time()
        return frame

    def release(self) -> None:
        self._state.opened = False

    def status(self) -> dict:
        return {**self._state.as_dict(), "warning": "synthetic test source; not a real camera"}


def make_provider(kind: str, source: str | int, *, width: int = 640, height: int = 480) -> CameraProvider:
    ok, reason = validate_source(kind, str(source))
    if not ok:
        raise ValueError(reason)
    kind = kind.lower()
    if kind == "webcam":
        return OpenCVProvider(str(source))
    if kind == "esp32":
        return ESP32Provider(str(source))
    if kind == "rtsp":
        return RTSPProvider(str(source))
    if kind == "mock":
        return MockProvider(width, height)
    raise ValueError(f"unknown camera kind '{kind}'")
