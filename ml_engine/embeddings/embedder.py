"""M4 — Face embeddings from the pretrained OpenCV Zoo SFace model.

SFace (``face_recognition_sface_2021dec.onnx``) expects a 112x112 aligned BGR
crop and returns a 128-D feature.  We L2-normalise it so cosine similarity is a
dot product.

There is intentionally **no fallback embedding**.  If the model is missing or
inference fails the caller gets ``ModelUnavailableError``/``InferenceError`` and
must not create a template or attendance record.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import cv2
import numpy as np

from ml_engine import config
from ml_engine.errors import InferenceError, ModelUnavailableError


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class FaceEmbedder:
    name = "SFace"
    model_version = config.SFACE_VERSION
    dim = config.EMBEDDING_DIM
    # The pipeline refuses biometric work unless a genuine network is loaded.
    is_fallback = False

    def __init__(self, model_path: str | Path | None = None):
        self.model_path = Path(model_path or config.SFACE_PATH)
        self.load_error: str | None = None
        self.checksum_verified = False
        self._recognizer: cv2.FaceRecognizerSF | None = None
        self._load()

    def _load(self) -> None:
        if not self.model_path.is_file():
            self.load_error = f"SFace model not found at {self.model_path}"
            return
        if os.getenv("ML_VERIFY_CHECKSUMS", "0").lower() in {"1", "true", "yes"}:
            actual = _sha256(self.model_path)
            if actual != config.SFACE_SHA256:
                self.load_error = (
                    f"SFace checksum mismatch: expected {config.SFACE_SHA256}, got {actual}"
                )
                return
            self.checksum_verified = True
        try:
            self._recognizer = cv2.FaceRecognizerSF.create(str(self.model_path), "")
        except Exception as exc:  # pragma: no cover - depends on the cv2 build
            self.load_error = f"SFace failed to load: {type(exc).__name__}: {exc}"

    @property
    def is_available(self) -> bool:
        return self._recognizer is not None

    def status(self) -> dict:
        return {
            "name": self.name,
            "version": self.model_version,
            "state": "ready" if self.is_available else "unavailable",
            "file": self.model_path.name,
            "embedding_dim": self.dim,
            "error": self.load_error,
            "checksum_verified": self.checksum_verified,
        }

    def require_available(self) -> None:
        if not self.is_available:
            raise ModelUnavailableError(self.load_error or "SFace embedder is unavailable")

    def generate(self, aligned_bgr: np.ndarray | None) -> np.ndarray:
        """Return a unit-length float32 embedding for an aligned crop."""
        self.require_available()
        if aligned_bgr is None or not isinstance(aligned_bgr, np.ndarray) or aligned_bgr.size == 0:
            raise InferenceError("Cannot embed an empty alignment result")
        if aligned_bgr.ndim != 3 or aligned_bgr.shape[2] != 3:
            raise InferenceError("SFace expects an HxWx3 BGR crop")
        crop = aligned_bgr
        if crop.shape[1] != config.FACE_CROP_SIZE or crop.shape[0] != config.FACE_CROP_SIZE:
            crop = cv2.resize(
                crop, (config.FACE_CROP_SIZE, config.FACE_CROP_SIZE),
                interpolation=cv2.INTER_LINEAR,
            )
        try:
            raw = self._recognizer.feature(crop)
        except cv2.error as exc:
            raise InferenceError(f"SFace inference failed: {exc}") from exc
        vector = np.asarray(raw, dtype=np.float32).reshape(-1)
        if vector.size != self.dim:
            raise InferenceError(f"SFace returned {vector.size} values, expected {self.dim}")
        if not np.isfinite(vector).all():
            raise InferenceError("SFace returned non-finite values")
        norm = float(np.linalg.norm(vector))
        if norm <= 1e-8:
            raise InferenceError("SFace returned a zero-length embedding")
        return (vector / norm).astype(np.float32)

    def validate(self, embedding: np.ndarray | None) -> bool:
        if embedding is None or not isinstance(embedding, np.ndarray):
            return False
        if embedding.shape != (self.dim,):
            return False
        if not np.isfinite(embedding).all():
            return False
        norm = float(np.linalg.norm(embedding))
        return 0.99 <= norm <= 1.01

    @staticmethod
    def cosine(a: np.ndarray, b: np.ndarray) -> float:
        a = np.asarray(a, dtype=np.float32).reshape(-1)
        b = np.asarray(b, dtype=np.float32).reshape(-1)
        if a.size != b.size:
            raise ValueError("Embedding dimensions differ; vectors are not comparable")
        denom = float(np.linalg.norm(a) * np.linalg.norm(b))
        return float(np.dot(a, b) / denom) if denom > 1e-12 else 0.0
