from conftest import make_session


def _sid(client, world):
    return make_session(client, world["h"]["f1"], world["course"].id, world["A"].id)


def test_valid_lifecycle(client, world):
    h = world["h"]["f1"]
    sid = _sid(client, world)
    assert client.get(f"/api/sessions/{sid}", headers=h).json()["status"] == "scheduled"
    r = client.post(f"/api/sessions/{sid}/start", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "active" and r.json()["started_at"]
    r = client.post(f"/api/sessions/{sid}/end", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "completed" and r.json()["ended_at"]


def test_invalid_transitions(client, world):
    h = world["h"]["f1"]
    sid = _sid(client, world)
    assert client.post(f"/api/sessions/{sid}/end", headers=h).status_code == 409          # scheduled -> end
    client.post(f"/api/sessions/{sid}/start", headers=h)
    assert client.post(f"/api/sessions/{sid}/start", headers=h).status_code == 409        # active -> start
    client.post(f"/api/sessions/{sid}/end", headers=h)
    assert client.post(f"/api/sessions/{sid}/start", headers=h).status_code == 409        # completed -> restart
    assert client.post(f"/api/sessions/{sid}/cancel", json={"reason": "too late"}, headers=h).status_code == 409


def test_cancel_requires_reason_and_blocks_attendance(client, world):
    h = world["h"]["f1"]
    sid = _sid(client, world)
    assert client.post(f"/api/sessions/{sid}/cancel", json={"reason": ""}, headers=h).status_code == 422
    assert client.post(f"/api/sessions/{sid}/cancel", json={"reason": "holiday declared"}, headers=h).status_code == 200
    assert client.post(f"/api/sessions/{sid}/start", headers=h).status_code == 409
    r = client.post("/api/attendance/manual", json={"student_id": world["students"]["A1"].id, "session_id": sid,
                                                    "status": "present", "reason": "roll call"}, headers=h)
    assert r.status_code == 409


def test_attendance_only_in_active_sessions(client, world):
    h = world["h"]["f1"]
    sid = _sid(client, world)
    body = {"student_id": world["students"]["A1"].id, "session_id": sid, "status": "present", "reason": "roll call"}
    assert client.post("/api/attendance/manual", json=body, headers=h).status_code == 409   # scheduled
    client.post(f"/api/sessions/{sid}/start", headers=h)
    assert client.post("/api/attendance/manual", json=body, headers=h).status_code == 201
    client.post(f"/api/sessions/{sid}/end", headers=h)
    body["student_id"] = world["students"]["A2"].id
    assert client.post("/api/attendance/manual", json=body, headers=h).status_code == 409   # completed


def test_student_from_other_section_rejected(client, world):
    h = world["h"]["f1"]
    sid = _sid(client, world)
    client.post(f"/api/sessions/{sid}/start", headers=h)
    r = client.post("/api/attendance/manual", json={"student_id": world["students"]["B1"].id, "session_id": sid,
                                                    "status": "present", "reason": "roll call"}, headers=h)
    assert r.status_code == 409


def test_session_validation(client, world):
    from datetime import datetime, timedelta, timezone
    h = world["h"]["f1"]
    s = datetime.now(timezone.utc)
    base = {"course_id": world["course"].id, "section_id": world["A"].id, "start_time": s.isoformat()}
    assert client.post("/api/sessions/", json={**base, "end_time": (s - timedelta(hours=1)).isoformat()}, headers=h).status_code == 422
    assert client.post("/api/sessions/", json={**base, "course_id": 999, "end_time": (s + timedelta(hours=1)).isoformat()}, headers=h).status_code == 422
    assert client.post("/api/sessions/", json={**base, "section_id": 999, "end_time": (s + timedelta(hours=1)).isoformat()}, headers=h).status_code == 422
    assert client.post("/api/sessions/", json={**base, "end_time": (s + timedelta(hours=1)).isoformat(),
                                               "checkpoint_offsets": "10,0"}, headers=h).status_code == 422
    # admin must name an assigned faculty owner
    ha = world["h"]["admin"]
    good = {**base, "end_time": (s + timedelta(hours=1)).isoformat()}
    assert client.post("/api/sessions/", json=good, headers=ha).status_code == 422
    assert client.post("/api/sessions/", json={**good, "faculty_id": world["users"]["f3"].id}, headers=ha).status_code == 403
    assert client.post("/api/sessions/", json={**good, "faculty_id": world["users"]["f1"].id}, headers=ha).status_code == 201


def test_correction_requires_owner_and_reason(client, world):
    h = world["h"]["f1"]
    sid = _sid(client, world)
    client.post(f"/api/sessions/{sid}/start", headers=h)
    rid = client.post("/api/attendance/manual", json={"student_id": world["students"]["A1"].id, "session_id": sid,
                                                      "status": "present", "reason": "roll call"}, headers=h).json()["id"]
    client.post(f"/api/sessions/{sid}/end", headers=h)
    assert client.post("/api/attendance/correct", json={"attendance_id": rid, "new_status": "absent", "reason": "x"}, headers=h).status_code == 422
    assert client.post("/api/attendance/correct", json={"attendance_id": rid, "new_status": "absent", "reason": "left early"},
                       headers=world["h"]["f2"]).status_code == 403
    r = client.post("/api/attendance/correct", json={"attendance_id": rid, "new_status": "absent", "reason": "left early"}, headers=h)
    assert r.status_code == 200
    audit = client.get("/api/audit/?action=attendance.corrected", headers=world["h"]["admin"]).json()
    assert audit and audit[0]["reason"] == "left early" and audit[0]["actor_email"] == "f1@college.edu"
