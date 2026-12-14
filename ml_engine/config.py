"""Model paths, pinned checksums and recognition defaults.

Everything is overridable with environment variables so a deployment can keep
weights outside the source tree.  The defaults point at the OpenCV Zoo checkpoints
shipped in ``ml_engine/checkpoints`` (see the NOTICE-*.txt files for licenses).
"""
from __future__ import annotations

import os
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = ML_DIR.parent


def _path_from_env(variable: str, default: Path) -> Path:
    raw = os.getenv(variable)
    if not raw:
        return default
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_absolute() else (PROJECT_ROOT / candidate)


CHECKPOINT_DIR = _path_from_env("ML_MODEL_DIR", ML_DIR / "checkpoints")
YUNET_PATH = _path_from_env("YUNET_MODEL", CHECKPOINT_DIR / "face_detection_yunet_2023mar.onnx")
SFACE_PATH = _path_from_env("SFACE_MODEL", CHECKPOINT_DIR / "face_recognition_sface_2021dec.onnx")
PAD_MODEL_PATH = _path_from_env("PAD_MODEL_PATH", CHECKPOINT_DIR / "pad_model.onnx")
PAD_MANIFEST_PATH = _path_from_env("PAD_MODEL_MANIFEST", Path(str(PAD_MODEL_PATH) + ".json"))

# Stable identifiers persisted with every template.  A template may only be
# compared with the model version that produced it.
YUNET_VERSION = "opencv-zoo-yunet-2023mar"
SFACE_VERSION = "opencv-zoo-sface-2021dec-112x112-128d"

# SHA-256 of the OpenCV Zoo release files (verified by scripts/download_models.py
# and by ``FaceEmbedder``/``FaceDetector`` at load time when PIN_VERIFY=1).
YUNET_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
SFACE_SHA256 = "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"

YUNET_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/"
    "face_detection_yunet/face_detection_yunet_2023mar.onnx"
)
SFACE_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/"
    "face_recognition_sface/face_recognition_sface_2021dec.onnx"
)

EMBEDDING_DIM = 128
FACE_CROP_SIZE = 112


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# SFace's documented cosine-similarity operating point is 0.363.  It is only a
# starting point: the persisted application setting is authoritative and should
# be recalibrated on a consented, identity-disjoint dataset.
DEFAULT_SFACE_THRESHOLD = _float("RECOGNITION_THRESHOLD", 0.363)
# Two candidates this close are reported as AMBIGUOUS instead of guessing.
AMBIGUITY_MARGIN = _float("RECOGNITION_AMBIGUITY_MARGIN", 0.035)

DETECTION_SCORE_THRESHOLD = _float("FACE_DETECTION_SCORE", 0.65)
DETECTION_NMS_THRESHOLD = _float("FACE_DETECTION_NMS", 0.3)
DETECTION_TOP_K = _int("FACE_DETECTION_TOP_K", 5000)
MIN_FACE_PIXELS = _int("FACE_MIN_PIXELS", 60)
MAX_FACES_PER_FRAME = _int("FACE_MAX_PER_FRAME", 20)

QUALITY_MIN_BLUR = _float("QUALITY_MIN_BLUR", 45.0)
QUALITY_MIN_BRIGHTNESS = _float("QUALITY_MIN_BRIGHTNESS", 40.0)
QUALITY_MAX_BRIGHTNESS = _float("QUALITY_MAX_BRIGHTNESS", 230.0)
QUALITY_MIN_CONTRAST = _float("QUALITY_MIN_CONTRAST", 12.0)
QUALITY_MAX_ROLL_DEGREES = _float("QUALITY_MAX_ROLL_DEGREES", 35.0)
QUALITY_MAX_YAW = _float("QUALITY_MAX_YAW", 0.55)

# PAD scores may only authorise attendance after a documented local evaluation.
# Until then the application refuses to auto-mark; faculty confirmation is required.
PAD_VALIDATED = os.getenv("PAD_VALIDATED", "0").lower() in {"1", "true", "yes"}
PAD_REAL_THRESHOLD = _float("PAD_REAL_THRESHOLD", 0.80)
PAD_FAKE_THRESHOLD = _float("PAD_FAKE_THRESHOLD", 0.20)
