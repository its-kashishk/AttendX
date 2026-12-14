from app.services import calibration


def test_status_exposes_calibration_and_keeps_automatic_attendance_off(client, world, monkeypatch, tmp_path):
    calibration.reset()
    monkeypatch.setattr(calibration, "_path", lambda: tmp_path / "absent.json")
    r = client.get("/api/recognition/status", headers=world["h"]["f1"])
    assert r.status_code == 200, r.text
    body = r.json()
    # Genuine models are present in this repository, but the supplied PAD artifact and any
    # calibration artifact are not approved, so automatic attendance must stay disabled.
    assert body["calibration"]["valid"] is False
    assert body["calibration"]["reason_code"] == "CALIBRATION_UNAVAILABLE"
    assert body["automatic_attendance_enabled"] is False
    assert body["pad"]["validated"] is False
    assert isinstance(body["threshold"], float)
    assert "calibration" in body["message"].lower()
    calibration.reset()


def test_recognition_result_is_advisory_without_calibration_and_pad(client, world, monkeypatch, tmp_path):
    import base64

    import numpy as np

    from app.api import recognition_routes
    from conftest import make_session

    class _FakePipeline:
        is_ready = True

        def load_gallery(self, db):
            return {}

        def process_base64(self, image, gallery, threshold=None):
            return {"status": "recognized", "face_count": 1, "quality_status": "ACCEPTED",
                    "liveness_status": "PAD_UNVALIDATED", "match_score": 0.9,
                    "identity_key": f"student_{world['students']['A1'].id}",
                    "model_version": "fake"}

    monkeypatch.setattr(recognition_routes, "require_genuine_model", lambda: _FakePipeline())
    calibration.reset()
    monkeypatch.setattr(calibration, "_path", lambda: tmp_path / "absent.json")
    sid = make_session(client, world["h"]["f1"], world["course"].id, world["A"].id)
    assert client.post(f"/api/sessions/{sid}/start", headers=world["h"]["f1"]).status_code == 200
    frame = base64.b64encode(np.zeros((8, 8, 3), dtype=np.uint8).tobytes()).decode()
    r = client.post("/api/recognition/recognize", json={"image": frame, "session_id": sid},
                    headers=world["h"]["f1"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["attendance"]["created"] is False
    assert body["attendance"]["reason_code"] in {"CALIBRATION_UNAVAILABLE", "PAD_UNVALIDATED"}
    assert body["calibration"]["valid"] is False
    calibration.reset()
