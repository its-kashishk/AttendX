# ML Engine (authoritative)

Genuine face pipeline used by the backend. Pure Python + OpenCV/ONNX Runtime; no
random or fallback embeddings. If a model is missing or inference fails, the
pipeline raises `ModelUnavailableError` and the backend fails closed.

## Modules

| Path | Responsibility |
|---|---|
| `detection/detector.py` | YuNet 2023mar face + 5-landmark detection |
| `alignment/aligner.py` | 5-landmark similarity transform to 112×112 (matches SFace `alignCrop`) |
| `quality/assessor.py` | size, sharpness, brightness, contrast and head-pose gates |
| `embeddings/embedder.py` | SFace 2021dec 128-D L2-normalised embedding |
| `recognition/matcher.py` | threshold + ambiguity-margin matching, best template per identity |
| `anti_spoofing/liveness.py` | fail-closed PAD policy (`PAD_UNAVAILABLE` / `PAD_UNVALIDATED`, never `LIVE` without validated PAD) |
| `camera/provider.py` | webcam / ESP32-CAM / RTSP / mock providers, source validation + sanitization |
| `pipeline.py` | orchestration: `model_status`, `enroll_frame`, `process_frame`, `process_frame_all`, `process_base64`, `load_gallery` |
| `config.py` | pinned checkpoint paths, SHA-256 and version strings |
| `errors.py` | typed pipeline errors |

## Models

`ml_engine/checkpoints/` holds:

- `face_detection_yunet_2023mar.onnx` — MIT (Shiqi Yu / OpenCV Zoo)
- `face_recognition_sface_2021dec.onnx` — Apache-2.0 (OpenCV Zoo)

Verify presence and checksums with `python scripts/download_models.py` from the
repository root. See `checkpoints/NOTICE-*.txt` for licenses. Do not place
student images or templates here.

## Tests

From the repository root:

```powershell
.\venv\Scripts\python.exe -m pytest ml_engine\tests -q
```

The tests use the real models. They do not require a camera, GPU or network.
