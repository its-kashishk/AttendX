"""M3 — Face quality assessment.

Checks resolution, blur, exposure, contrast and (when landmarks are available)
head pose.  The result is advisory for the UI and a hard gate for automatic
attendance: a rejected crop never reaches the embedder.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from ml_engine import config


class QualityAssessor:
    def __init__(
        self,
        blur_threshold: float | None = None,
        brightness_low: float | None = None,
        brightness_high: float | None = None,
        min_face_size: int | None = None,
        min_contrast: float | None = None,
    ):
        self.blur_threshold = config.QUALITY_MIN_BLUR if blur_threshold is None else float(blur_threshold)
        self.brightness_low = config.QUALITY_MIN_BRIGHTNESS if brightness_low is None else float(brightness_low)
        self.brightness_high = config.QUALITY_MAX_BRIGHTNESS if brightness_high is None else float(brightness_high)
        self.min_face_size = config.MIN_FACE_PIXELS if min_face_size is None else int(min_face_size)
        self.min_contrast = config.QUALITY_MIN_CONTRAST if min_contrast is None else float(min_contrast)

    def assess(
        self,
        face_crop_bgr: np.ndarray | None,
        bbox: list[int] | None = None,
        landmarks: np.ndarray | None = None,
        frame_shape: tuple[int, ...] | None = None,
    ) -> dict:
        reasons: list[str] = []
        scores: dict = {}
        if face_crop_bgr is None or not isinstance(face_crop_bgr, np.ndarray) or face_crop_bgr.size == 0:
            return {"status": "REJECTED", "reason": "empty crop", "reasons": ["empty crop"], "scores": {}}

        h, w = face_crop_bgr.shape[:2]
        scores["face_size"] = [int(w), int(h)]
        if min(w, h) < self.min_face_size:
            reasons.append(f"face too small ({w}x{h} < {self.min_face_size}px)")

        gray = cv2.cvtColor(face_crop_bgr, cv2.COLOR_BGR2GRAY) if face_crop_bgr.ndim == 3 else face_crop_bgr
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        scores["blur_laplacian"] = round(lap_var, 2)
        if lap_var < self.blur_threshold:
            reasons.append(f"image is blurry (sharpness {lap_var:.1f} < {self.blur_threshold:.0f})")

        brightness = float(np.mean(gray))
        scores["brightness"] = round(brightness, 2)
        if brightness < self.brightness_low:
            reasons.append(f"face is too dark (brightness {brightness:.1f})")
        elif brightness > self.brightness_high:
            reasons.append(f"face is over-exposed (brightness {brightness:.1f})")

        contrast = float(np.std(gray))
        scores["contrast"] = round(contrast, 2)
        if contrast < self.min_contrast:
            reasons.append(f"low contrast ({contrast:.1f} < {self.min_contrast:.0f}); possible occlusion")

        if bbox is not None and frame_shape is not None and len(frame_shape) >= 2:
            frame_area = float(frame_shape[0] * frame_shape[1])
            face_area = float(bbox[2] * bbox[3])
            ratio = face_area / frame_area if frame_area > 0 else 0.0
            scores["face_area_ratio"] = round(ratio, 5)
            if ratio < 0.008:
                reasons.append("face occupies too little of the frame; move closer")

        if landmarks is not None:
            pose = self._pose(landmarks, scores)
            if pose:
                reasons.append(pose)

        if reasons:
            return {"status": "REJECTED", "reason": "; ".join(reasons), "reasons": reasons, "scores": scores}
        return {"status": "ACCEPTED", "reason": None, "reasons": [], "scores": scores}

    @staticmethod
    def _pose(landmarks: np.ndarray, scores: dict) -> str | None:
        pts = np.asarray(landmarks, dtype=np.float32)
        if pts.shape != (5, 2) or not np.isfinite(pts).all():
            return "invalid facial landmarks"
        eye_distance = float(np.linalg.norm(pts[1] - pts[0]))
        scores["eye_distance"] = round(eye_distance, 2)
        if eye_distance < 8.0:
            return "facial landmarks are inconsistent"
        roll = math.degrees(math.atan2(float(pts[1][1] - pts[0][1]), float(pts[1][0] - pts[0][0])))
        scores["roll_degrees"] = round(roll, 2)
        yaw = float(((pts[2][0] - (pts[0][0] + pts[1][0]) / 2.0) / max(eye_distance, 1e-6)))
        scores["yaw_ratio"] = round(yaw, 3)
        if abs(roll) > config.QUALITY_MAX_ROLL_DEGREES:
            return f"head is tilted too far ({roll:.0f}°)"
        if abs(yaw) > config.QUALITY_MAX_YAW:
            return "face is turned too far from the camera"
        return None
