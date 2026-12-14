"""M2 — Landmark-based face alignment.

A five-point similarity transform maps the YuNet landmarks onto the standard
ArcFace/SFace reference positions.  The same reference points are used by
OpenCV's ``FaceRecognizerSF::alignCrop``, so the 112x112 RGB/BGR crop is exactly
what SFace expects.

Unusable geometry (missing landmarks, cross-eyes, extreme roll/yaw, a tiny face)
is rejected instead of being silently centre-cropped.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from ml_engine import config

# Reference layout for 112x112 (ArcFace standard, also used by SFace alignCrop).
REFERENCE_112 = np.array(
    [
        [38.2946, 51.6963],   # subject's right eye
        [73.5318, 51.5014],   # subject's left eye
        [56.0252, 71.7366],   # nose tip
        [41.5493, 92.3655],   # right mouth corner
        [70.7299, 92.2041],   # left mouth corner
    ],
    dtype=np.float32,
)


class FaceAligner:
    def __init__(self, output_size: int | tuple[int, int] = config.FACE_CROP_SIZE):
        self.output_size = (output_size, output_size) if isinstance(output_size, int) else output_size
        self.reference = REFERENCE_112 * (
            np.array(self.output_size, dtype=np.float32) / config.FACE_CROP_SIZE
        )

    def validate(self, landmarks: np.ndarray | None) -> tuple[bool, str | None, dict]:
        """Return (ok, reason, metrics) for a 5x2 landmark array."""
        if landmarks is None:
            return False, "landmarks missing", {}
        pts = np.asarray(landmarks, dtype=np.float32)
        if pts.shape != (5, 2):
            return False, "landmarks must be a 5x2 array", {}
        if not np.isfinite(pts).all():
            return False, "landmarks contain non-finite values", {}
        eye_distance = float(np.linalg.norm(pts[1] - pts[0]))
        if eye_distance < 8.0:
            return False, "eye landmarks are too close together", {"eye_distance": eye_distance}
        dx, dy = float(pts[1][0] - pts[0][0]), float(pts[1][1] - pts[0][1])
        roll = math.degrees(math.atan2(dy, dx))
        if abs(roll) > config.QUALITY_MAX_ROLL_DEGREES:
            return False, f"head roll {roll:.0f}° exceeds {config.QUALITY_MAX_ROLL_DEGREES:.0f}°", {
                "roll_degrees": roll
            }
        eye_mid_x = (pts[0][0] + pts[1][0]) / 2.0
        yaw = float((pts[2][0] - eye_mid_x) / max(eye_distance, 1e-6))
        if abs(yaw) > config.QUALITY_MAX_YAW:
            return False, "face is turned too far from the camera", {"yaw_ratio": yaw}
        return True, None, {"eye_distance": eye_distance, "roll_degrees": roll, "yaw_ratio": yaw}

    def align(self, image_bgr: np.ndarray | None, landmarks: np.ndarray | None) -> np.ndarray | None:
        """Warp the full frame so the face is upright and 112x112, or return None."""
        if image_bgr is None or not isinstance(image_bgr, np.ndarray) or image_bgr.size == 0:
            return None
        ok, _reason, _metrics = self.validate(landmarks)
        if not ok:
            return None
        src = np.asarray(landmarks, dtype=np.float32)
        try:
            matrix, _inliers = cv2.estimateAffinePartial2D(
                src, self.reference, method=cv2.LMEDS, ransacReprojThreshold=5.0
            )
        except cv2.error:
            return None
        if matrix is None or not np.isfinite(matrix).all():
            return None
        # A non-uniform or mirrored transform indicates bad landmarks.
        linear = matrix[:, :2]
        det = float(np.linalg.det(linear))
        if det <= 0:
            return None
        scale = math.sqrt(abs(det))
        if not 0.15 <= scale <= 20.0:
            return None
        aligned = cv2.warpAffine(
            image_bgr, matrix, self.output_size,
            flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
        )
        if aligned is None or aligned.size == 0:
            return None
        return aligned

    # Kept for backwards compatibility with older call sites that only have a
    # crop.  A plain resize is NOT a valid alignment for recognition, so it is
    # clearly marked as such and never used by the pipeline.
    def resize_only(self, face_crop_bgr: np.ndarray) -> np.ndarray | None:
        if face_crop_bgr is None or face_crop_bgr.size == 0:
            return None
        return cv2.resize(face_crop_bgr, self.output_size, interpolation=cv2.INTER_LINEAR)
