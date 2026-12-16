"""Regression tests for the local PAD+face demo preview.

Safety invariants asserted:
- genuine PAD model produces advisory scores (real ONNX inference) but remains UNVALIDATED
- demo preview never writes attendance rows to the real database
- preview decision is always blocked by PAD_VALIDATION_GATE_BLOCKED while PAD is unvalidated
"""
import base64

import cv2
import numpy as np

from app.models.attendance import AttendanceRecord
from app.services import demo_preview


def _frame_b64() -> str:
    img = np.zeros((120, 120, 3), dtype=np.uint8)
    img[:] = (80, 90, 100)
    ok, buf = cv2.imencode('.jpg', img)
    assert ok
    return base64.b64encode(buf.tobytes()).decode()


def test_demo_preview_returns_advisory_scores_and_never_writes_attendance(client, world, monkeypatch):
    from app.api import recognition_routes

    demo_preview.reset()

    class _FakePipeline:
        is_ready = True

        def load_gallery(self, db):
            return {}

        def process_base64(self, image, gallery, threshold=None):
            # A realistic "recognized + real-looking advisory PAD score" result.
            return {
                "status": "recognized",
                "face_count": 1,
                "quality_status": "ACCEPTED",
                "quality_reason": None,
                "liveness_status": "PAD_UNVALIDATED",
                "liveness_reason": "PAD scores are advisory until a local evaluation is documented",
                "match_score": 0.91,
                "identity_key": f"student_{world['students']['A1'].id}",
                "model_version": "opencv-zoo-sface-2021dec-112x112-128d",
                "detector_version": "opencv-zoo-yunet-2023mar",
                "faces": [{
                    "bbox": [10, 10, 60, 60],
                    "landmarks": [[20,20],[50,20],[35,35],[25,55],[45,55]],
                    "detector_confidence": 0.99,
                    "quality": {"blur_laplacian": 120.0, "brightness": 110.0},
                    "quality_status": "ACCEPTED",
                    "quality_reason": None,
                }],
                "match": {"status": "recognized", "threshold": 0.42, "candidates": [
                    {"identity_key": f"student_{world['students']['A1'].id}", "score": 0.91},
                    {"identity_key": "student_999", "score": 0.12},
                ]},
                "pad": {
                    "status": "PAD_SCORE_UNVALIDATED",
                    "bona_fide_score": 0.997,
                    "spoof_score": 0.003,
                    "raw_output": [2.1, -2.1],
                    "output_kind": "logits",
                    "validated": False,
                    "evaluation_accepted": False,
                    "deployment_approved": False,
                    "message": "Model-derived advisory score only.",
                },
            }

    monkeypatch.setattr(recognition_routes, "require_genuine_model", lambda: _FakePipeline())

    before = client.get("/api/attendance/", headers=world["h"]["admin"]).json()
    before_n = len(before)

    r = client.post("/api/recognition/demo-preview", json={"image": _frame_b64(), "label": "test"},
                    headers=world["h"]["f1"])
    assert r.status_code == 200, r.text
    body = r.json()

    # Real PAD model-derived scores are surfaced.
    assert body["pad_advisory"]["status"] == "PAD_SCORE_UNVALIDATED"
    assert body["pad_advisory"]["bona_fide_score"] == 0.997
    assert body["pad_advisory"]["spoof_score"] == 0.003
    assert body["pad_advisory"]["validated"] is False
    assert body["pad_advisory"]["evaluation_accepted"] is False
    assert body["pad_advisory"]["advisory_label"] == "LIKELY_REAL_ADVISORY"

    # Decision is explicitly blocked by PAD validation gate (never eligible).
    d = body["demo_decision"]
    assert d["preview_eligible"] is False
    assert d["pad_validated"] is False
    assert d["would_write_real_attendance"] is False
    assert "PAD_VALIDATION_GATE_BLOCKED" in d["blocked_reasons"]
    assert body["attendance"]["created"] is False
    assert body["attendance"]["demo_only"] is True

    # No real attendance DB rows written.
    after = client.get("/api/attendance/", headers=world["h"]["admin"]).json()
    assert len(after) == before_n

    # In-memory preview log exists.
    listing = client.get("/api/recognition/demo-preview", headers=world["h"]["f1"])
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert len(items) >= 1
    assert items[0]["db_written"] is False
    assert items[0]["pad_validated"] is False

    # Reset clears in-memory only.
    reset = client.post("/api/recognition/demo-preview/reset", headers=world["h"]["f1"])
    assert reset.status_code == 200
    assert client.get("/api/recognition/demo-preview", headers=world["h"]["f1"]).json()["summary"]["count"] == 0


def test_demo_preview_blocks_spoof_advisory(client, world, monkeypatch):
    from app.api import recognition_routes
    demo_preview.reset()

    class _FakePipeline:
        is_ready = True
        def load_gallery(self, db): return {}
        def process_base64(self, image, gallery, threshold=None):
            return {"status": "recognized", "face_count": 1, "quality_status": "ACCEPTED",
                    "quality_reason": None, "liveness_status": "PAD_UNVALIDATED", "liveness_reason": "advisory",
                    "match_score": 0.95, "identity_key": f"student_{world['students']['A1'].id}",
                    "model_version": "m", "detector_version": "d", "faces": [{"bbox":[1,1,2,2],"landmarks":[],"quality_status":"ACCEPTED"}],
                    "match": {"status":"recognized","threshold":0.4,"candidates":[]},
                    "pad": {"status":"PAD_SCORE_UNVALIDATED","bona_fide_score":0.01,"spoof_score":0.99,
                            "validated": False, "evaluation_accepted": False, "deployment_approved": False, "message":"advisory"}}

    monkeypatch.setattr(recognition_routes, "require_genuine_model", lambda: _FakePipeline())
    r = client.post("/api/recognition/demo-preview", json={"image": _frame_b64()}, headers=world["h"]["f1"])
    assert r.status_code == 200
    body = r.json()
    assert body["pad_advisory"]["advisory_label"] == "LIKELY_SPOOF_ADVISORY"
    assert body["demo_decision"]["pad_advisory_pass"] is False
    assert "PAD_ADVISORY_NOT_REAL" in body["demo_decision"]["blocked_reasons"]
    assert "PAD_VALIDATION_GATE_BLOCKED" in body["demo_decision"]["blocked_reasons"]
    assert body["demo_decision"]["preview_eligible"] is False


def test_demo_preview_prefers_primary_face_pad_scores(client, world, monkeypatch):
    from app.api import recognition_routes

    demo_preview.reset()

    class FakePipeline:
        is_ready = True

        def load_gallery(self, db):
            return {}

        def process_base64(self, image, gallery, threshold=None):
            return {
                "status": "recognized",
                "quality_status": "ACCEPTED",
                "liveness_status": "PAD_UNVALIDATED",
                "match_score": 0.91,
                "identity_key": f"student_{world['students']['A1'].id}",
                "face_count": 2,
                "faces": [
                    {
                        "status": "unknown",
                        "match_score": 0.0,
                        "bbox": [1, 1, 20, 20],
                        "landmarks": [],
                        "quality_status": "ACCEPTED",
                        "pad": {
                            "status": "PAD_SCORE_UNVALIDATED",
                            "bona_fide_score": 0.01,
                            "spoof_score": 0.99,
                            "validated": False,
                            "evaluation_accepted": False,
                            "deployment_approved": False,
                            "message": "First face advisory.",
                        },
                    },
                    {
                        "status": "recognized",
                        "match_score": 0.91,
                        "bbox": [10, 10, 60, 60],
                        "landmarks": [],
                        "quality_status": "ACCEPTED",
                        "pad": {
                            "status": "PAD_SCORE_UNVALIDATED",
                            "bona_fide_score": 0.997,
                            "spoof_score": 0.003,
                            "raw_output": [2.1, -2.1],
                            "output_kind": "logits",
                            "validated": False,
                            "evaluation_accepted": False,
                            "deployment_approved": False,
                            "message": "Face-level advisory inference.",
                        },
                    },
                ],
                "match": {"status": "recognized", "threshold": 0.42, "candidates": []},
                "pad": {"validated": False, "state": "configured_unvalidated"},
            }

    monkeypatch.setattr(
        recognition_routes, "require_genuine_model", lambda: FakePipeline()
    )

    response = client.post(
        "/api/recognition/demo-preview",
        json={"image": _frame_b64()},
        headers=world["h"]["f1"],
    )

    assert response.status_code == 200, response.text
    body = response.json()

    assert body["pad_advisory"]["status"] == "PAD_SCORE_UNVALIDATED"
    assert body["pad_advisory"]["bona_fide_score"] == 0.997
    assert body["pad_advisory"]["spoof_score"] == 0.003
    assert body["pad_advisory"]["validated"] is False

    decision = body["demo_decision"]
    assert decision["preview_eligible"] is False
    assert decision["pad_validated"] is False
    assert "PAD_VALIDATION_GATE_BLOCKED" in decision["blocked_reasons"]
    assert body["attendance"]["created"] is False
    assert body["attendance"]["demo_only"] is True
    assert body["primary_face"]["bbox"] == [10, 10, 60, 60]
