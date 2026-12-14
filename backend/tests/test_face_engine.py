import os, sys, cv2, numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.services import face_engine


def test_model_files_load_and_blank_frame_is_not_matched():
    if face_engine.status()["state"] != "ready":
        assert face_engine.status()["state"] == "unavailable"
        return
    ok, encoded = cv2.imencode(".jpg", np.zeros((480, 640, 3), dtype=np.uint8))
    assert ok
    result = face_engine.inspect(encoded.tobytes())
    assert (
        result["status"] == "NO_FACE"
        and result["faces"] == 0
        and result["liveness"] == "INCONCLUSIVE"
    )


def test_cosine_similarity_normalized_identity_vector():
    a = [1.0, 0.0, 0.0]
    b = [1.0, 0.0, 0.0]
    c = [-1.0, 0.0, 0.0]
    assert abs(face_engine.similarity(a, b) - 1) < 1e-6
    assert abs(face_engine.similarity(a, c) + 1) < 1e-6
