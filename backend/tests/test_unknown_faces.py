"""Unknown-face logging: privacy rules, cooldown, permissions and API shape."""
import base64

import cv2
import numpy as np

from app.api import recognition_routes
from app.models.unknown_face import UnknownFaceEvent
from app.services import unknown_face_service as svc
from conftest import make_session


def _unknown_result(status="unknown", score=0.31):
    return {
        "status": status,
        "identity_key": None,
        "match_score": score,
        "quality_status": "ACCEPTED",
        "liveness_status": "PAD_UNAVAILABLE",
        "model_version": "opencv-zoo-sface-2021dec-112x112-128d",
        "detector_version": "opencv-zoo-yunet-2023mar",
        "face_count": 1,
        "match": {"threshold": 0.42, "runner_up_score": None},
    }


def test_event_stores_only_non_biometric_metadata(db):
    event = svc.log_event(db, session_id=None, camera_source="webcam", result=_unknown_result())
    assert event is not None
    assert event.status == "unknown"
    assert event.best_score == 0.31
    assert event.camera_source == "webcam"
    columns = set(UnknownFaceEvent.__table__.columns.keys())
    for forbidden in ("embedding", "image", "crop", "snapshot", "frame"):
        assert forbidden not in columns


def test_duplicate_within_cooldown_is_suppressed(db):
    assert svc.log_event(db, session_id=None, camera_source="webcam",
                         result=_unknown_result()) is not None
    assert svc.log_event(db, session_id=None, camera_source="webcam",
                         result=_unknown_result()) is None


def test_recognized_or_ambiguous_handling(db):
    assert svc.log_event(db, session_id=None, camera_source="webcam",
                         result=_unknown_result(status="recognized")) is None
    event = svc.log_event(db, session_id=None, camera_source="cctv:video",
                          result=_unknown_result(status="ambiguous"))
    assert event is not None and event.status == "ambiguous"


def test_api_permissions_and_acknowledge(client, world, db):
    svc.log_event(db, session_id=None, camera_source="webcam", result=_unknown_result())
    staff = world["h"]["f1"]
    listed = client.get("/api/unknown-faces/", headers=staff)
    assert listed.status_code == 200 and len(listed.json()) == 1
    assert "image" not in listed.json()[0]
    stats = client.get("/api/unknown-faces/stats", headers=staff)
    assert stats.status_code == 200 and stats.json()["images_stored"] is False
    ack = client.post(f"/api/unknown-faces/{listed.json()[0]['id']}/acknowledge", headers=staff)
    assert ack.status_code == 200 and ack.json()["acknowledged_by"] is not None
    assert client.get("/api/unknown-faces/", headers=world["h"]["sA1"]).status_code == 403
    purge = client.delete("/api/unknown-faces/purge", headers=world["h"]["admin"])
    assert purge.status_code == 200 and purge.json()["deleted"] == 0


class _FakePipeline:
    def load_gallery(self, db):
        return {}

    def process_base64(self, image, gallery, threshold=None):
        return _unknown_result()


def test_recognition_logs_unknown_only_inside_a_session(client, world, db, monkeypatch):
    monkeypatch.setattr(recognition_routes, "require_genuine_model", lambda: _FakePipeline())
    sid = make_session(client, world["h"]["f1"], world["course"].id, world["A"].id)
    assert client.post(f"/api/sessions/{sid}/start", headers=world["h"]["f1"]).status_code == 200
    payload = {"image": "x" * 200, "session_id": sid}
    first = client.post("/api/recognition/recognize", json=payload, headers=world["h"]["f1"])
    assert first.status_code == 200
    assert first.json()["attendance"]["created"] is False
    second = client.post("/api/recognition/recognize", json=payload, headers=world["h"]["f1"])
    assert second.status_code == 200
    db.expire_all()
    rows = db.query(UnknownFaceEvent).filter(UnknownFaceEvent.session_id == sid).all()
    assert len(rows) == 1                       # second call suppressed by cooldown
    assert rows[0].camera_source == "webcam"


def test_enrollment_reports_each_rejected_image(client, world):
    from app.services.ml_runtime import model_status
    if model_status()["status"] != "ready":
        import pytest
        pytest.skip("genuine models are not installed")
    ok, encoded = cv2.imencode(".jpg", np.zeros((240, 320, 3), dtype=np.uint8))
    assert ok
    blank = "data:image/jpeg;base64," + base64.b64encode(encoded.tobytes()).decode()
    sid = world["students"]["A1"].id
    r = client.post(f"/api/students/{sid}/enroll", json={"images": [blank, blank, blank]},
                    headers=world["h"]["f1"])
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert detail["accepted"] == 0 and len(detail["results"]) == 3
    assert all(item["status"] == "rejected" for item in detail["results"])
    assert all("no face" in item["reason"] for item in detail["results"])
