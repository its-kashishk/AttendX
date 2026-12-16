"""Unified face pipeline: frame -> recognition results (shared contract).

The pipeline is genuine and fail-closed:

* detection  : OpenCV Zoo YuNet (pretrained ONNX)
* alignment  : five-landmark similarity transform to 112x112
* embedding  : OpenCV Zoo SFace (pretrained ONNX, 128-D, L2-normalised)
* matching   : cosine similarity with unknown / ambiguity rejection
* liveness   : PAD policy only (no heuristic "LIVE")

If a model is missing, ``model_status()`` reports ``model_unavailable`` and the
backend refuses biometric work.  There is no fallback embedding and no random
vector anywhere in this file.
"""
from __future__ import annotations

import datetime

import numpy as np

from ml_engine import config
from ml_engine.alignment.aligner import FaceAligner
from ml_engine.anti_spoofing.liveness import LivenessDetector
from ml_engine.detection.detector import FaceDetector
from ml_engine.embeddings.embedder import FaceEmbedder
from ml_engine.errors import InferenceError, ModelUnavailableError
from ml_engine.quality.assessor import QualityAssessor
from ml_engine.recognition.matcher import IdentityMatcher


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


class FacePipeline:
    def __init__(self, threshold: float | None = None, pad=None, pad_status=None):
        self.detector = FaceDetector()
        self.aligner = FaceAligner()
        self.quality = QualityAssessor()
        self.embedder = FaceEmbedder()
        self.matcher = IdentityMatcher(threshold=threshold)
        self.liveness = LivenessDetector(pad=pad, pad_status=pad_status)

    # ------------------------------------------------------------------ health
    @property
    def is_ready(self) -> bool:
        return self.detector.is_available and self.embedder.is_available

    def model_status(self) -> dict:
        pad = self.liveness.status()
        ready = self.is_ready
        messages = []
        if not self.detector.is_available:
            messages.append(self.detector.load_error or "face detector unavailable")
        if not self.embedder.is_available:
            messages.append(self.embedder.load_error or "face embedder unavailable")
        if not ready:
            status = "model_unavailable"
        else:
            status = "ready"
        return {
            "status": status,
            "genuine_models": True,
            "detector": self.detector.status(),
            "embedding_model": self.embedder.model_version,
            "embedding_model_genuine": self.embedder.is_available,
            "embedding_dim": self.embedder.dim,
            "pad": pad,
            "liveness_validated": bool(pad.get("validated", False)),
            "automatic_attendance_enabled": bool(ready and pad.get("validated", False) and config.PAD_VALIDATED),
            "message": ("Face recognition models are loaded. " + (
                "Automatic attendance is enabled." if (pad.get("validated") and config.PAD_VALIDATED)
                else "Automatic attendance stays off until a validated PAD model is installed; "
                     "recognised students can be confirmed by faculty.")) if ready else (
                "Face recognition is unavailable: " + "; ".join(messages)),
        }

    # ----------------------------------------------------------------- gallery
    def load_gallery(self, db) -> dict:
        """Active students x templates of the *current* model version only.

        Incompatible vectors are never compared: the model version and dimension
        must both match, the byte length must match the dimension, and the vector
        must be finite with a non-zero norm.
        """
        from app.models.student import FaceTemplate, Student

        gallery: dict[str, list[np.ndarray]] = {}
        if not self.embedder.is_available:
            return gallery
        templates = (
            db.query(FaceTemplate)
            .join(Student, Student.id == FaceTemplate.student_id)
            .filter(
                Student.enrollment_status == "active",
                FaceTemplate.model_version == self.embedder.model_version,
                FaceTemplate.embedding_dim == self.embedder.dim,
            )
            .all()
        )
        for template in templates:
            raw = template.embedding or b""
            if len(raw) != self.embedder.dim * 4:
                continue
            emb = np.frombuffer(raw, dtype=np.float32)
            if emb.size != self.embedder.dim or not np.isfinite(emb).all():
                continue
            norm = float(np.linalg.norm(emb))
            if norm <= 1e-8:
                continue
            gallery.setdefault(f"student_{template.student_id}", []).append((emb / norm).astype(np.float32))
        return gallery

    # -------------------------------------------------------------- enrollment
    def enroll_frame(self, image_bgr) -> dict:
        """Validate one enrollment image and return an embedding (or a reason)."""
        if not self.is_ready:
            raise ModelUnavailableError(
                self.detector.load_error or self.embedder.load_error or "face models unavailable"
            )
        face, reason = self.detector.detect_single(image_bgr)
        if face is None:
            return {"ok": False, "error": reason, "quality": None}
        quality = self.quality.assess(
            face["crop"], face["bbox"], face["landmarks"], image_bgr.shape
        )
        if quality["status"] != "ACCEPTED":
            return {"ok": False, "error": f"quality rejected ({quality['reason']})", "quality": quality}
        aligned = self.aligner.align(image_bgr, face["landmarks"])
        if aligned is None:
            return {"ok": False, "error": "face alignment failed; recapture with a frontal view",
                    "quality": {**quality, "status": "REJECTED"}}
        try:
            embedding = self.embedder.generate(aligned)
        except (InferenceError, ModelUnavailableError) as exc:
            return {"ok": False, "error": f"embedding failed ({exc})", "quality": quality}
        if not self.embedder.validate(embedding):
            return {"ok": False, "error": "embedding failed validation", "quality": quality}
        return {"ok": True, "error": None, "embedding": embedding, "quality": quality,
                "detector_confidence": face["confidence"], "bbox": face["bbox"]}

    # ------------------------------------------------------------- recognition
    def _analyse_face(self, image_bgr, face: dict, index: int, gallery: dict,
                      threshold: float | None = None) -> dict:
        quality = self.quality.assess(face["crop"], face["bbox"], face["landmarks"], image_bgr.shape)
        base = {
            "face_index": index,
            "bbox": face["bbox"],
            "detector_confidence": face["confidence"],
            "landmarks": [[round(float(x), 2), round(float(y), 2)] for x, y in face["landmarks"]],
            "landmarks_normalized": [[round(float(x), 4), round(float(y), 4)]
                                     for x, y in face["landmarks_normalized"]],
            "quality_status": quality["status"],
            "quality_reason": quality["reason"],
            "quality": quality["scores"],
            "model_version": self.embedder.model_version,
            "detector_version": self.detector.model_version,
            "timestamp": _now_iso(),
        }
        if quality["status"] != "ACCEPTED":
            return {**base, "status": "quality_rejected", "identity_key": None, "match_score": 0.0,
                    "liveness_status": "INCONCLUSIVE"}

        liveness = self.liveness.predict(image_bgr, face["bbox"])
        base["liveness_status"] = liveness["status"]
        base["liveness_reason"] = liveness.get("reason")
        pad_result = liveness.get("pad")
        if isinstance(pad_result, dict):
            base["pad"] = dict(pad_result)
        else:
            base["pad"] = {k: v for k, v in liveness.items()
                           if k in ("bona_fide_score", "spoof_score", "validated")}
        if liveness["status"] == "SPOOF_SUSPECTED":
            return {**base, "status": "spoof_suspected", "identity_key": None, "match_score": 0.0}

        aligned = self.aligner.align(image_bgr, face["landmarks"])
        if aligned is None:
            return {**base, "status": "quality_rejected", "quality_status": "REJECTED",
                    "quality_reason": "face alignment failed", "identity_key": None, "match_score": 0.0}
        try:
            embedding = self.embedder.generate(aligned)
        except (InferenceError, ModelUnavailableError) as exc:
            return {**base, "status": "model_error", "identity_key": None, "match_score": 0.0,
                    "error": str(exc)}

        match = self.matcher.match(embedding, gallery, threshold=threshold)
        match_public = {k: v for k, v in match.items() if k != "identity_key"}
        return {
            **base,
            "status": match["status"],
            "identity_key": match.get("identity_key"),
            "match_score": float(match.get("match_score") or 0.0),
            "match": match_public,
        }

    def process_frame_all(self, image_bgr, gallery: dict, max_faces: int | None = None,
                          threshold: float | None = None) -> dict:
        if not self.is_ready:
            raise ModelUnavailableError(
                self.detector.load_error or self.embedder.load_error or "face models unavailable"
            )
        faces = self.detector.detect(image_bgr, max_faces=max_faces)
        results = [self._analyse_face(image_bgr, face, i, gallery, threshold)
                   for i, face in enumerate(faces)]
        order = {"recognized": 0, "ambiguous": 1, "unknown": 2, "quality_rejected": 3,
                 "spoof_suspected": 4, "model_error": 5}
        primary = min(results, key=lambda r: (order.get(r["status"], 9),
                                              -float(r.get("match_score") or 0.0))) if results else None
        payload = {
            "status": primary["status"] if primary else "no_face",
            "faces": results,
            "face_count": len(results),
            "identity_key": primary.get("identity_key") if primary else None,
            "match_score": primary.get("match_score", 0.0) if primary else 0.0,
            "quality_status": primary.get("quality_status", "REJECTED") if primary else "REJECTED",
            "quality_reason": primary.get("quality_reason") if primary else (
                "no face detected" if not results else None),
            "liveness_status": primary.get("liveness_status", "INCONCLUSIVE") if primary else "INCONCLUSIVE",
            "model_version": self.embedder.model_version,
            "detector_version": self.detector.model_version,
            "timestamp": _now_iso(),
            "demo_mode": False,
            "recognition_available": True,
            "gallery_size": len(gallery),
            "pad": self.liveness.status(),
        }
        return payload

    def process_frame(self, image_bgr, gallery: dict, threshold: float | None = None) -> dict:
        """Backwards-compatible single-result view (largest/most-relevant face)."""
        return self.process_frame_all(image_bgr, gallery, threshold=threshold)

    def process_base64(self, b64_str: str, gallery: dict, threshold: float | None = None) -> dict:
        from ml_engine.camera.webcam import b64_to_cv2

        image = b64_to_cv2(b64_str)
        if image is None:
            return {
                "status": "invalid_image", "faces": [], "face_count": 0, "identity_key": None,
                "match_score": 0.0, "quality_status": "REJECTED", "quality_reason": "image could not be decoded",
                "liveness_status": "INCONCLUSIVE", "model_version": self.embedder.model_version,
                "timestamp": _now_iso(), "demo_mode": False, "recognition_available": True,
            }
        return self.process_frame_all(image, gallery, threshold=threshold)
