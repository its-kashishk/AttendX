"""Camera provider discovery and probe (webcam/ESP32/RTSP/mock)."""


def test_provider_catalogue_is_staff_only(client, world):
    staff = client.get("/api/cameras/providers", headers=world["h"]["f1"])
    assert staff.status_code == 200
    kinds = {p["kind"] for p in staff.json()}
    assert kinds == {"webcam", "esp32", "rtsp", "mock"}
    assert client.get("/api/cameras/providers", headers=world["h"]["sA1"]).status_code == 403


def test_mock_probe_returns_a_frame_without_storing_it(client, world):
    r = client.post("/api/cameras/probe", json={"kind": "mock", "source": "mock"},
                    headers=world["h"]["f1"])
    assert r.status_code == 200
    body = r.json()
    assert body["opened"] is True and body["frame_received"] is True
    assert body["frame_size"] == [640, 480]
    assert "frame" not in body and "image" not in body
    assert body["status"]["warning"]


def test_invalid_camera_source_is_rejected(client, world):
    r = client.post("/api/cameras/probe", json={"kind": "rtsp", "source": "file:///etc/passwd"},
                    headers=world["h"]["f1"])
    assert r.status_code == 422
