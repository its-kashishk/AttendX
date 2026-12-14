"""Download and verify the genuine OpenCV Zoo face models.

The application has **no fallback embedder**.  It needs both files below:

* ``face_detection_yunet_2023mar.onnx``   (MIT, Shiqi Yu / OpenCV Zoo)
* ``face_recognition_sface_2021dec.onnx`` (Apache-2.0, OpenCV Zoo)

Existing files are verified against the pinned SHA-256 and never overwritten on
a mismatch.  See ``ml_engine/checkpoints/NOTICE-*.txt`` for the licenses.
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml_engine import config  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure(url: str, path: Path, expected: str, label: str) -> bool:
    if path.is_file():
        actual = sha256(path)
        if actual == expected:
            print(f"[OK] {label}: present and checksum verified ({path.name})")
            return True
        print(f"[ERROR] {label}: checksum mismatch for {path}")
        print(f"        expected {expected}")
        print(f"        actual   {actual}")
        print("        The file was left untouched. Delete it and re-run to download a fresh copy.")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    print(f"[INFO] Downloading {label} from {url}")
    try:
        urllib.request.urlretrieve(url, tmp)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        print(f"[ERROR] Download failed: {type(exc).__name__}: {exc}")
        return False
    actual = sha256(tmp)
    if actual != expected:
        tmp.unlink(missing_ok=True)
        print(f"[ERROR] {label}: downloaded file failed checksum verification.")
        return False
    tmp.replace(path)
    print(f"[OK] {label}: downloaded and verified ({path.name})")
    return True


def smoke_load() -> bool:
    try:
        import cv2
    except ImportError:
        print("[WARN] OpenCV is not installed in this interpreter; skipping the load smoke test.")
        return True
    try:
        cv2.FaceDetectorYN.create(str(config.YUNET_PATH), "", (320, 320), 0.75, 0.3, 5000)
        cv2.FaceRecognizerSF.create(str(config.SFACE_PATH), "")
    except Exception as exc:
        print(f"[ERROR] OpenCV could not load the models: {type(exc).__name__}: {exc}")
        return False
    print("[OK] OpenCV loaded both models (detector + recognizer).")
    return True


def main() -> int:
    print(f"Model directory: {config.CHECKPOINT_DIR}")
    ok = ensure(config.YUNET_URL, config.YUNET_PATH, config.YUNET_SHA256, "YuNet detector")
    ok = ensure(config.SFACE_URL, config.SFACE_PATH, config.SFACE_SHA256, "SFace embedder") and ok
    if ok:
        ok = smoke_load()
    print("[INFO] Licenses: ml_engine/checkpoints/NOTICE-YuNet-MIT.txt, "
          "ml_engine/checkpoints/NOTICE-SFace-Apache-2.0.txt")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
