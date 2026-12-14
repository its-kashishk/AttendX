"""Spec-driven preprocessing for a PAD network, plus strict spec validation.

The module is intentionally a *description interpreter*: the caller supplies a
manifest describing the exact preprocessing an artifact expects, and this module
validates that description and applies it in one place so the backend, offline
inspection and evaluation tools cannot drift apart.

Two resize/crop families are supported:

``STRETCH`` (default)
    Resize the whole crop to ``input_size x input_size``.  This is the legacy
    behaviour and remains the default so old manifests keep their meaning.

``LETTERBOX``
    Preserve aspect ratio, then reflect-pad to a square.  This reproduces the
    FaceNox v1.0.0 inference pipeline (see
    ``docs/PAD_RECOVERY_INVESTIGATION.md``), including the 1.5x square crop and
    ``INTER_LANCZOS4``/``INTER_AREA`` auto-selection.

The supplied ``pad_model.onnx`` is now bound to the FaceNox v1.0.0 inference
pipeline.  That does **not** mean it may authorise attendance: evaluation and
deployment approval remain separate gates.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

SUPPORTED_LAYOUTS = ("NCHW", "NHWC")
SUPPORTED_COLORS = ("BGR", "RGB")
SUPPORTED_RESIZE_MODES = ("STRETCH", "LETTERBOX")
SUPPORTED_INTERPOLATION = ("AREA", "LANCZOS4", "AUTO")
SUPPORTED_BORDERS = ("NONE", "CONSTANT", "REFLECT101")
MIN_INPUT_SIZE = 16
MAX_INPUT_SIZE = 512
MIN_CROP_EXPANSION = 1.0
MAX_CROP_EXPANSION = 8.0


class PreprocessSpecError(ValueError):
    """Raised when a manifest's preprocessing description is unusable."""


def canonical_sha256(payload: Any) -> str:
    """Hash a JSON-compatible value canonically (sorted keys, no whitespace)."""
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _triplet(value: Any, field: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise PreprocessSpecError(f"{field} must be a list of three numbers")
    try:
        out = [float(v) for v in value]
    except (TypeError, ValueError) as exc:
        raise PreprocessSpecError(f"{field} must contain only numbers") from exc
    if not all(np.isfinite(out)):
        raise PreprocessSpecError(f"{field} must be finite")
    return out


def _choice(value: Any, field: str, allowed: tuple[str, ...], default: str) -> str:
    if value is None:
        return default
    text = str(value).strip().upper()
    if text not in allowed:
        raise PreprocessSpecError(f"{field} must be one of {', '.join(allowed)}")
    return text


@dataclass(frozen=True)
class PreprocessSpec:
    input_size: int
    layout: str = "NCHW"
    color: str = "BGR"
    scale: float = 1.0 / 255.0
    mean: tuple[float, float, float] = (0.0, 0.0, 0.0)
    std: tuple[float, float, float] = (1.0, 1.0, 1.0)
    resize_mode: str = "STRETCH"
    interpolation: str = "AREA"
    border: str = "NONE"
    crop_expansion: float = 1.0
    crop_square: bool = False

    @classmethod
    def from_manifest(cls, data: dict, *, require_verified: bool = True) -> "PreprocessSpec":
        if not isinstance(data, dict):
            raise PreprocessSpecError("preprocessing spec must be an object")
        if require_verified and not bool(data.get("verified")):
            raise PreprocessSpecError("preprocessing has not been verified for this artifact")
        try:
            size = int(data["input_size"])
        except (KeyError, TypeError, ValueError) as exc:
            raise PreprocessSpecError("input_size is required") from exc
        if not MIN_INPUT_SIZE <= size <= MAX_INPUT_SIZE:
            raise PreprocessSpecError(f"input_size must be between {MIN_INPUT_SIZE} and {MAX_INPUT_SIZE}")
        layout = _choice(data.get("layout"), "layout", SUPPORTED_LAYOUTS, "NCHW")
        color = _choice(data.get("color"), "color", SUPPORTED_COLORS, "BGR")
        try:
            scale = float(data.get("scale", 1.0 / 255.0))
        except (TypeError, ValueError) as exc:
            raise PreprocessSpecError("scale must be numeric") from exc
        if not np.isfinite(scale) or scale <= 0:
            raise PreprocessSpecError("scale must be a positive finite number")
        mean = _triplet(data.get("mean", [0, 0, 0]), "mean")
        std = _triplet(data.get("std", [1, 1, 1]), "std")
        if any(v == 0 for v in std):
            raise PreprocessSpecError("std cannot contain zero")
        resize_mode = _choice(data.get("resize_mode"), "resize_mode", SUPPORTED_RESIZE_MODES, "STRETCH")
        interpolation = _choice(data.get("interpolation"), "interpolation", SUPPORTED_INTERPOLATION, "AREA")
        border = _choice(data.get("border"), "border", SUPPORTED_BORDERS, "NONE")
        try:
            expansion = float(data.get("crop_expansion", 1.0))
        except (TypeError, ValueError) as exc:
            raise PreprocessSpecError("crop_expansion must be numeric") from exc
        if not np.isfinite(expansion) or not MIN_CROP_EXPANSION <= expansion <= MAX_CROP_EXPANSION:
            raise PreprocessSpecError(
                f"crop_expansion must be between {MIN_CROP_EXPANSION} and {MAX_CROP_EXPANSION}"
            )
        crop_square = bool(data.get("crop_square", False))
        if resize_mode == "LETTERBOX" and border == "NONE":
            raise PreprocessSpecError("letterbox resize requires border=REFLECT101 or CONSTANT")
        if crop_square and expansion < MIN_CROP_EXPANSION:
            raise PreprocessSpecError("crop_square requires crop_expansion >= 1.0")
        return cls(input_size=size, layout=layout, color=color, scale=scale,
                   mean=tuple(mean), std=tuple(std), resize_mode=resize_mode,
                   interpolation=interpolation, border=border,
                   crop_expansion=expansion, crop_square=crop_square)

    def as_dict(self) -> dict:
        return {
            "input_size": self.input_size,
            "layout": self.layout,
            "color": self.color,
            "scale": self.scale,
            "mean": list(self.mean),
            "std": list(self.std),
            "resize_mode": self.resize_mode,
            "interpolation": self.interpolation,
            "border": self.border,
            "crop_expansion": self.crop_expansion,
            "crop_square": self.crop_square,
        }

    @property
    def fingerprint(self) -> str:
        """Stable SHA-256 of the normalised preprocessing specification."""
        return canonical_sha256(self.as_dict())


def _border_type(spec: PreprocessSpec) -> int:
    return cv2.BORDER_REFLECT_101 if spec.border == "REFLECT101" else cv2.BORDER_CONSTANT


def _interpolation_code(spec: PreprocessSpec, ratio: float, *, letterbox: bool) -> int:
    if spec.interpolation == "AREA":
        return cv2.INTER_AREA
    if spec.interpolation == "LANCZOS4":
        return cv2.INTER_LANCZOS4
    # AUTO: FaceNox uses LANCZOS4 when enlarging and INTER_AREA otherwise.
    if letterbox and ratio > 1.0:
        return cv2.INTER_LANCZOS4
    return cv2.INTER_AREA


def _pad_to_square(image: np.ndarray, target: int, spec: PreprocessSpec) -> np.ndarray:
    delta_w = target - image.shape[1]
    delta_h = target - image.shape[0]
    if delta_w < 0 or delta_h < 0:
        raise ValueError("padding target is smaller than the resized image")
    top, bottom = delta_h // 2, delta_h - (delta_h // 2)
    left, right = delta_w // 2, delta_w - (delta_w // 2)
    value = (0, 0, 0) if spec.border == "CONSTANT" else None
    if value is None:
        return cv2.copyMakeBorder(image, top, bottom, left, right, _border_type(spec))
    return cv2.copyMakeBorder(image, top, bottom, left, right, _border_type(spec), value=value)


def crop_face(frame: np.ndarray, box: list[int] | tuple[int, int, int, int],
              spec: PreprocessSpec | None = None) -> np.ndarray:
    """Return a face crop for a detector box.

    With no spec (or the legacy default spec) the box is clamped to the frame.
    With ``crop_expansion``/``crop_square`` the FaceNox square crop is applied:
    expand around the box centre by the factor, clamp to the frame and
    reflect-pad back to the exact square size.  This is byte-for-byte compatible
    with FaceNox v1.0.0 ``src/inference/preprocess.py::crop``.
    """
    if frame is None or not hasattr(frame, "shape") or frame.ndim < 2:
        raise ValueError("frame is not a decodable image")
    try:
        x, y, w, h = [int(v) for v in box]
    except (TypeError, ValueError) as exc:
        raise ValueError("bounding box must contain four integers") from exc

    legacy = spec is None or (spec.crop_expansion == 1.0 and not spec.crop_square)
    if legacy:
        height, width = frame.shape[:2]
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(width, x + max(0, w)), min(height, y + max(0, h))
        crop = frame[y0:y1, x0:x1]
        if crop.size == 0:
            raise ValueError("empty face crop")
        return crop

    if w <= 0 or h <= 0:
        raise ValueError("Invalid bbox dimensions")

    max_dim = max(w, h)
    center_x = x + w / 2
    center_y = y + h / 2
    expansion = float(spec.crop_expansion)  # type: ignore[union-attr]
    crop_size = int(max_dim * expansion)
    if crop_size <= 0:
        raise ValueError("expanded crop is empty")

    x0 = int(center_x - max_dim * expansion / 2)
    y0 = int(center_y - max_dim * expansion / 2)
    height, width = frame.shape[:2]

    crop_x1 = max(0, x0)
    crop_y1 = max(0, y0)
    crop_x2 = min(width, x0 + crop_size)
    crop_y2 = min(height, y0 + crop_size)
    if crop_x2 <= crop_x1 or crop_y2 <= crop_y1:
        raise ValueError("empty face crop")

    top_pad = int(max(0, -y0))
    left_pad = int(max(0, -x0))
    bottom_pad = int(max(0, (y0 + crop_size) - height))
    right_pad = int(max(0, (x0 + crop_size) - width))

    crop = frame[crop_y1:crop_y2, crop_x1:crop_x2, :]
    result = cv2.copyMakeBorder(crop, top_pad, bottom_pad, left_pad, right_pad,
                                cv2.BORDER_REFLECT_101)
    if result.shape[0] != crop_size or result.shape[1] != crop_size:
        raise ValueError(
            f"Crop size mismatch: expected {crop_size}x{crop_size}, "
            f"got {result.shape[0]}x{result.shape[1]}"
        )
    return result


def _letterbox(crop: np.ndarray, spec: PreprocessSpec) -> np.ndarray:
    old_size = crop.shape[:2]
    ratio = float(spec.input_size) / max(old_size)
    scaled_shape = tuple(int(v * ratio) for v in old_size)
    if scaled_shape[0] <= 0 or scaled_shape[1] <= 0:
        raise ValueError(f"image aspect ratio cannot be letterboxed: {old_size}")
    resized = cv2.resize(crop, (scaled_shape[1], scaled_shape[0]),
                         interpolation=_interpolation_code(spec, ratio, letterbox=True))
    return _pad_to_square(resized, spec.input_size, spec)


def to_tensor(crop: np.ndarray, spec: PreprocessSpec) -> np.ndarray:
    """Resize and normalise a face crop into a float32 batch of one."""
    if crop is None or crop.size == 0:
        raise ValueError("empty face crop")
    if spec.resize_mode == "LETTERBOX":
        resized = _letterbox(crop, spec)
    else:
        resized = cv2.resize(
            crop,
            (spec.input_size, spec.input_size),
            interpolation=_interpolation_code(spec, 1.0, letterbox=False),
        )
    resized = resized.astype(np.float32)
    # Channel order must be fixed *before* the per-channel mean/std are applied.
    if spec.color == "RGB":
        resized = resized[:, :, ::-1]
    mean = np.asarray(spec.mean, dtype=np.float32).reshape(1, 1, 3)
    std = np.asarray(spec.std, dtype=np.float32).reshape(1, 1, 3)
    # Upstream computes ``arr.astype(float32) / 255.0``.  Multiplying by the
    # float 1/255 can differ by one ULP, so reproduce the division exactly when
    # the spec uses that scale; every other scale stays a multiplication.
    if float(spec.scale) == 1.0 / 255.0:
        tensor = resized / np.float32(255.0)
    else:
        tensor = resized * float(spec.scale)
    tensor = (tensor - mean) / std
    if spec.layout == "NCHW":
        tensor = np.transpose(tensor, (2, 0, 1))
    tensor = np.ascontiguousarray(tensor[None, ...], dtype=np.float32)
    if not np.isfinite(tensor).all():
        raise ValueError("preprocessed tensor contains non-finite values")
    return tensor


def softmax(logits: np.ndarray) -> np.ndarray:
    values = np.asarray(logits, dtype=np.float64).reshape(-1)
    if values.size == 0 or not np.isfinite(values).all():
        raise ValueError("logits are empty or non-finite")
    shifted = values - values.max()
    exp = np.exp(shifted)
    total = exp.sum()
    if not np.isfinite(total) or total <= 0:
        raise ValueError("softmax denominator is invalid")
    return exp / total
