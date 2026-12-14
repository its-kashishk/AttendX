"""OpenCV Zoo YuNet + SFace inference. No synthetic match path is provided."""

import os, cv2, numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DETECTOR = Path(
    os.getenv(
        "YUNET_MODEL", ROOT / "ml_engine/checkpoints/face_detection_yunet_2023mar.onnx"
    )
)
RECOGNIZER = Path(
    os.getenv(
        "SFACE_MODEL",
        ROOT / "ml_engine/checkpoints/face_recognition_sface_2021dec.onnx",
    )
)
VERSION = "opencv-zoo-yunet-sface-2021dec"


def status():
    ok = DETECTOR.is_file() and RECOGNIZER.is_file()
    return {
        "state": "ready" if ok else "unavailable",
        "provider": "OpenCV YuNet + SFace",
        "version": VERSION,
        "detector_file": DETECTOR.name,
        "recognizer_file": RECOGNIZER.name,
        "missing": [str(p) for p in (DETECTOR, RECOGNIZER) if not p.is_file()],
        "liveness": "unavailable — model not configured; human review required",
    }


def load():
    s = status()
    if s["state"] != "ready":
        raise RuntimeError(
            "Face models unavailable; run scripts/download_models.py and review model license"
        )
    return cv2.FaceDetectorYN.create(
        str(DETECTOR), "", (320, 320), 0.75, 0.3, 5000
    ), cv2.FaceRecognizerSF.create(str(RECOGNIZER), "")


def inspect(image_bytes):
    import cv2

    arr = np.frombuffer(image_bytes, np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Image could not be decoded")
    detector, recognizer = load()
    h, w = image.shape[:2]
    detector.setInputSize((w, h))
    _, faces = detector.detect(image)
    if faces is None or len(faces) == 0:
        return {
            "status": "NO_FACE",
            "faces": 0,
            "quality": "RETRY",
            "liveness": "INCONCLUSIVE",
        }
    results = []
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    for face in faces:
        x, y, bw, bh = map(int, face[:4])
        x = max(0, x)
        y = max(0, y)
        bw = min(bw, w - x)
        bh = min(bh, h - y)
        crop = gray[y : y + bh, x : x + bw]
        sharp = float(cv2.Laplacian(crop, cv2.CV_64F).var()) if crop.size else 0
        brightness = float(crop.mean()) if crop.size else 0
        good = bw >= 100 and bh >= 100 and sharp >= 25 and 45 <= brightness <= 220
        aligned = recognizer.alignCrop(image, face)
        embedding = recognizer.feature(aligned).reshape(-1).astype(np.float32)
        results.append(
            {
                "box": [x, y, bw, bh],
                # YuNet landmark index 2 is the nose tip (x,y). Normalize to
                # the face box so short temporal sequences can be compared.
                "nose_x_normalized": float((face[8] - x) / max(bw, 1)),
                "detector_score": float(face[-1]),
                "quality": "PASS" if good else "RETRY",
                "quality_detail": {
                    "face_pixels": min(bw, bh),
                    "sharpness": round(sharp, 1),
                    "brightness": round(brightness, 1),
                },
                "embedding": embedding.tolist(),
            }
        )
    return {
        "status": "FACE_DETECTED",
        "faces": len(results),
        "results": results,
        "liveness": "INCONCLUSIVE",
    }


def similarity(a, b):
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
