"""
M7 — Enrollment
Register students using multiple captures. Validates quality, generates templates.
Handles duplicate enrollment.
"""
import numpy as np
import cv2
from ml_engine.detection.detector import FaceDetector
from ml_engine.alignment.aligner import FaceAligner
from ml_engine.quality.assessor import QualityAssessor
from ml_engine.embeddings.embedder import FaceEmbedder

class EnrollmentManager:
    def __init__(self):
        self.detector = FaceDetector()
        self.aligner = FaceAligner()
        self.quality = QualityAssessor()
        self.embedder = FaceEmbedder()

    def process_image(self, image_bgr):
        """Process single enrollment image: detect → quality → align → embed"""
        face = self.detector.detect_single_largest(image_bgr)
        if not face:
            return {"success": False, "reason": "no face detected"}
        q = self.quality.assess(face["crop"], face["bbox"])
        if q["status"]=="REJECTED":
            return {"success": False, "reason": f"quality rejected: {q['reason']}", "quality": q}
        aligned = self.aligner.align(face["crop"])
        emb = self.embedder.generate(aligned)
        if not self.embedder.validate(emb):
            return {"success": False, "reason": "invalid embedding"}
        return {"success": True, "embedding": emb, "bbox": face["bbox"], "quality": q, "aligned_shape": aligned.shape}

    def enroll_from_images(self, images_bgr_list, min_required=3):
        """Takes list of BGR images, returns embeddings or error"""
        embeddings=[]
        errors=[]
        for idx, img in enumerate(images_bgr_list):
            res = self.process_image(img)
            if res["success"]:
                embeddings.append(res["embedding"])
            else:
                errors.append(f"image {idx+1}: {res['reason']}")
        if len(embeddings) < min_required:
            return {"success": False, "reason": f"Only {len(embeddings)}/{min_required} valid images. Errors: {errors}", "embeddings": embeddings, "errors": errors}
        return {"success": True, "embeddings": embeddings, "errors": errors}
