"""M1 — Face detection with OpenCV Zoo YuNet (ONNX, CPU).

Returns every accepted face with its bounding box, five facial landmarks and the
raw YuNet row (the layout SFace's ``alignCrop`` expects).  There is no Haar
fallback and no "pick the largest face" shortcut: callers decide what a
multi-face frame means.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import cv2
import numpy as np

from ml_engine import config
from ml_engine.errors import ModelUnavailableError


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class FaceDetector:
    name = "YuNet"
    model_version = config.YUNET_VERSION

    def __init__(
        self,
        model_path: str | Path | None = None,
        *,
        score_threshold: float | None = None,
        nms_threshold: float | None = None,
        min_face_pixels: int | None = None,
    ):
        self.model_path = Path(model_path or config.YUNET_PATH)
        self.score_threshold = config.DETECTION_SCORE_THRESHOLD if score_threshold is None else float(score_threshold)
        self.nms_threshold = config.DETECTION_NMS_THRESHOLD if nms_threshold is None else float(nms_threshold)
        self.min_face_pixels = config.MIN_FACE_PIXELS if min_face_pixels is None else int(min_face_pixels)
        self.load_error: str | None = None
        self.checksum_verified = False
        self._net: cv2.FaceDetectorYN | None = None
        self._load()

    # ------------------------------------------------------------------ loading
    def _load(self) -> None:
        if not self.model_path.is_file():
            self.load_error = f"YuNet model not found at {self.model_path}"
            return
        if os.getenv("ML_VERIFY_CHECKSUMS", "0").lower() in {"1", "true", "yes"}:
            actual = _sha256(self.model_path)
            if actual != config.YUNET_SHA256:
                self.load_error = (
                    f"YuNet checksum mismatch: expected {config.YUNET_SHA256}, got {actual}"
                )
                return
            self.checksum_verified = True
        try:
            self._net = cv2.FaceDetectorYN.create(
                str(self.model_path), "", (320, 320),
                self.score_threshold, self.nms_threshold, config.DETECTION_TOP_K,
            )
        except Exception as exc:  # pragma: no cover - depends on the cv2 build
            self.load_error = f"YuNet failed to load: {type(exc).__name__}: {exc}"

    @property
    def is_available(self) -> bool:
        return self._net is not None

    def status(self) -> dict:
        return {
            "name": self.name,
            "version": self.model_version,
            "state": "ready" if self.is_available else "unavailable",
            "file": self.model_path.name,
            "error": self.load_error,
            "checksum_verified": self.checksum_verified,
        }

    def require_available(self) -> None:
        if not self.is_available:
            raise ModelUnavailableError(self.load_error or "YuNet detector is unavailable")

    # ---------------------------------------------------------------- inference
    def detect(self, image_bgr: np.ndarray, *, max_faces: int | None = None) -> list[dict]:
        """Detect faces in a BGR frame.

        Each item: ``bbox`` [x, y, w, h], ``crop`` (BGR view), ``confidence``,
        ``landmarks`` (5x2 float32, pixel coordinates), ``landmarks_normalized``
        and ``row`` (the raw Nx15 YuNet output row).
        """
        self.require_available()
        if image_bgr is None or not isinstance(image_bgr, np.ndarray) or image_bgr.size == 0:
            return []
        if image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
            raise ValueError("detect() expects an HxWx3 BGR image")

        height, width = image_bgr.shape[:2]
        if height < 20 or width < 20:
            return []
        self._net.setInputSize((width, height))
        try:
            _, rows = self._net.detect(image_bgr)
        except cv2.error as exc:  # pragma: no cover - cv2 build specific
            raise ValueError(f"YuNet inference failed: {exc}") from exc
        if rows is None or len(rows) == 0:
            return []

        results: list[dict] = []
        limit = config.MAX_FACES_PER_FRAME if max_faces is None else int(max_faces)
        for row in np.asarray(rows, dtype=np.float32):
            if row.shape[0] < 15:
                continue
            score = float(row[14])
            if not np.isfinite(score) or score < self.score_threshold:
                continue
            x, y, w, h = (int(round(v)) for v in row[:4])
            x = max(0, min(x, width - 1))
            y = max(0, min(y, height - 1))
            w = max(1, min(w, width - x))
            h = max(1, min(h, height - y))
            if min(w, h) < self.min_face_pixels:
                continue
            crop = image_bgr[y:y + h, x:x + w]
            if crop.size == 0:
                continue
            landmarks = row[4:14].reshape(5, 2).astype(np.float32)
            if not np.isfinite(landmarks).all():
                continue
            landmarks[:, 0] = np.clip(landmarks[:, 0], 0, width - 1)
            landmarks[:, 1] = np.clip(landmarks[:, 1], 0, height - 1)
            normalized = (landmarks - np.array([x, y], dtype=np.float32)) / np.array(
                [max(w, 1), max(h, 1)], dtype=np.float32
            )
            results.append({
                "bbox": [x, y, w, h],
                "crop": crop,
                "confidence": round(score, 6),
                "landmarks": landmarks,
                "landmarks_normalized": normalized,
                "row": row.copy(),
            })
            if len(results) >= limit:
                break
        return results

    def detect_single(self, image_bgr: np.ndarray) -> tuple[dict | None, str | None]:
        """Enrollment helper: exactly one face or an explicit reason."""
        faces = self.detect(image_bgr)
        if not faces:
            return None, "no face detected"
        if len(faces) > 1:
            return None, f"{len(faces)} faces detected; enrollment images must contain one person"
        return faces[0], None

    # Kept for callers that explicitly want the largest face (CCTV frames).
    def detect_single_largest(self, image_bgr: np.ndarray) -> dict | None:
        faces = self.detect(image_bgr)
        if not faces:
            return None
        return max(faces, key=lambda f: f["bbox"][2] * f["bbox"][3])
