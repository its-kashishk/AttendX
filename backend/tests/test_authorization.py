from conftest import make_session


def test_student_cannot_create_course_session_student_or_attendance(client, world):
    h = world["h"]["sA1"]
    assert client.post("/api/courses/", json={"code": "X1", "name": "x"}, headers=h).status_code == 403
    assert client.post("/api/students/", json={"college_id": "Z", "full_name": "z", "branch": "CSE", "semester": "5",
                                               "section": "A"}, headers=h).status_code == 403
    assert client.post("/api/sessions/", json={}, headers=h).status_code in (403, 422)
    assert client.post("/api/attendance/manual", json={"student_id": 1, "session_id": 1, "status": "present",
                                                       "reason": "trying"}, headers=h).status_code == 403


def test_faculty_cannot_create_course(client, world):
    assert client.post("/api/courses/", json={"code": "X1", "name": "x"}, headers=world["h"]["f1"]).status_code == 403


def test_student_cannot_export_or_view_admin_data(client, world):
    h = world["h"]["sA1"]
    for url in ("/api/reports/attendance?format=csv", "/api/attendance/percentages", "/api/users/",
                "/api/analytics/overview", "/api/audit/", "/api/cctv/suggestions/pending"):
        assert client.get(url, headers=h).status_code == 403, url


def test_student_sees_only_self(client, world):
    h = world["h"]["sA1"]
    me = world["students"]["A1"].id
    rows = client.get("/api/students/", headers=h).json()
    assert [r["id"] for r in rows] == [me]
    assert client.get(f"/api/students/{world['students']['A2'].id}", headers=h).status_code == 404
    assert client.get(f"/api/attendance/percentage/{world['students']['A2'].id}", headers=h).status_code == 404
    assert client.get(f"/api/attendance/percentage/{me}", headers=h).status_code == 200


def test_faculty_sees_only_assigned_sections(client, world):
    ids = {r["college_id"] for r in client.get("/api/students/", headers=world["h"]["f1"]).json()}
    assert ids == {"A1", "A2", "A3"}
    b1 = world["students"]["B1"].id
    assert client.get(f"/api/students/{b1}", headers=world["h"]["f1"]).status_code == 404
    assert client.get(f"/api/students/{b1}", headers=world["h"]["f3"]).status_code == 200


def test_faculty_cannot_create_session_for_unassigned_section(client, world):
    from datetime import datetime, timedelta, timezone
    s = datetime.now(timezone.utc)
    r = client.post("/api/sessions/", json={"course_id": world["course"].id, "section_id": world["B"].id,
                                            "start_time": s.isoformat(), "end_time": (s + timedelta(hours=1)).isoformat()},
                    headers=world["h"]["f1"])
    assert r.status_code == 403


def test_faculty_a_cannot_manage_faculty_b_session(client, world):
    sid = make_session(client, world["h"]["f1"], world["course"].id, world["A"].id)
    f2 = world["h"]["f2"]          # same course & section, but not the owner
    assert client.get(f"/api/sessions/{sid}", headers=f2).status_code == 200      # may view
    assert client.post(f"/api/sessions/{sid}/start", headers=f2).status_code == 403
    assert client.post(f"/api/sessions/{sid}/cancel", json={"reason": "not mine"}, headers=f2).status_code == 403
    f3 = world["h"]["f3"]          # different section: cannot even see it
    assert client.get(f"/api/sessions/{sid}", headers=f3).status_code == 404
    assert client.post(f"/api/sessions/{sid}/start", headers=f3).status_code == 404
    client.post(f"/api/sessions/{sid}/start", headers=world["h"]["f1"])
    r = client.post("/api/attendance/manual", json={"student_id": world["students"]["A1"].id, "session_id": sid,
                                                    "status": "present", "reason": "manual check"}, headers=f2)
    assert r.status_code == 403


def test_faculty_a_cannot_review_faculty_b_suggestions(client, world):
    sid = make_session(client, world["h"]["f1"], world["course"].id, world["A"].id, attendance_mode="cctv")
    h1 = world["h"]["f1"]
    client.post(f"/api/sessions/{sid}/start", headers=h1)
    cps = client.post(f"/api/cctv/sessions/{sid}/checkpoints/schedule", headers=h1).json()
    for cp in cps:
        client.post(f"/api/cctv/sessions/{sid}/checkpoints/{cp['id']}/observe",
                    json={"student_id": world["students"]["A1"].id, "outcome": "PRESENT_OBSERVED"}, headers=h1)
    sugs = client.post(f"/api/cctv/sessions/{sid}/aggregate", headers=h1).json()["suggestions"]
    sug = next(s for s in sugs if s["student_id"] == world["students"]["A1"].id)
    assert client.post(f"/api/cctv/suggestions/{sug['id']}/review", json={"action": "approve"},
                       headers=world["h"]["f2"]).status_code == 403
    assert client.post(f"/api/cctv/suggestions/{sug['id']}/review", json={"action": "approve"},
                       headers=world["h"]["f3"]).status_code == 404
    assert client.post(f"/api/cctv/suggestions/{sug['id']}/review", json={"action": "approve"},
                       headers=world["h"]["admin"]).status_code == 200


def test_faculty_export_contains_only_own_scope(client, world):
    h1, h3 = world["h"]["f1"], world["h"]["f3"]
    sa = make_session(client, h1, world["course"].id, world["A"].id)
    sb = make_session(client, h3, world["course"].id, world["B"].id)
    for sid, h, st in ((sa, h1, "A1"), (sb, h3, "B1")):
        client.post(f"/api/sessions/{sid}/start", headers=h)
        client.post("/api/attendance/manual", json={"student_id": world["students"][st].id, "session_id": sid,
                                                    "status": "present", "reason": "roll call"}, headers=h)
    csv_text = client.get("/api/reports/attendance?format=csv", headers=h1).text
    assert "Student A1" in csv_text and "Student B1" not in csv_text
    admin_csv = client.get("/api/reports/attendance?format=csv", headers=world["h"]["admin"]).text
    assert "Student A1" in admin_csv and "Student B1" in admin_csv


def test_threshold_and_settings_admin_only(client, world):
    assert client.post("/api/recognition/threshold", json={"threshold": 0.5}, headers=world["h"]["f1"]).status_code == 403
    assert client.post("/api/recognition/threshold", json={"threshold": 0.0}, headers=world["h"]["admin"]).status_code == 422
    assert client.post("/api/recognition/threshold", json={"threshold": 0.55}, headers=world["h"]["admin"]).status_code == 200
    assert client.get("/api/recognition/threshold", headers=world["h"]["f1"]).json()["threshold"] == 0.55
    assert client.put("/api/settings/", json={"low_attendance_threshold": 80}, headers=world["h"]["f1"]).status_code == 403


def test_admin_user_and_assignment_management(client, world):
    h = world["h"]["admin"]
    r = client.post("/api/users/", json={"email": "new@college.edu", "full_name": "New", "role": "faculty",
                                         "password": "Another!Pass1"}, headers=h)
    assert r.status_code == 201
    fid = r.json()["id"]
    r = client.post("/api/assignments/", json={"faculty_id": fid, "course_id": world["course"].id,
                                               "section_id": world["B"].id}, headers=h)
    assert r.status_code == 201
    assert client.post("/api/assignments/", json={"faculty_id": fid, "course_id": world["course"].id,
                                                  "section_id": world["B"].id}, headers=h).status_code == 409
    assert client.post("/api/users/", json={"email": "s@college.edu", "full_name": "S", "role": "student",
                                            "password": "Another!Pass1"}, headers=h).status_code == 422


def test_admin_student_management(client, world):
    h = world["h"]["admin"]
    body = {"college_id": "c9", "full_name": "New Student", "branch": "CSE", "semester": "5", "section": "B"}
    r = client.post("/api/students/", json=body, headers=h)
    assert r.status_code == 201 and r.json()["college_id"] == "C9" and r.json()["section_id"] == world["B"].id
    assert client.post("/api/students/", json=body, headers=h).status_code == 409          # duplicate college ID
    sid = r.json()["id"]
    moved = client.put(f"/api/students/{sid}", json={"section": "A"}, headers=h).json()
    assert moved["section_id"] == world["A"].id
    assert client.get("/api/students/?q=new", headers=h).json()[0]["id"] == sid               # search
    assert client.post(f"/api/students/{sid}/deactivate", headers=h).status_code == 200
    assert sid not in [x["student_id"] for x in client.get("/api/attendance/percentages", headers=h).json()]
    assert client.put(f"/api/students/{sid}", json={"full_name": "x"}, headers=world["h"]["f1"]).status_code == 403
