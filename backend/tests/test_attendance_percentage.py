from app.models import Course, FacultyAssignment
from conftest import make_session


def _run(client, h, course_id, section_id, marks, end=True, cancel=False):
    sid = make_session(client, h, course_id, section_id)
    if cancel:
        client.post(f"/api/sessions/{sid}/cancel", json={"reason": "cancelled class"}, headers=h)
        return sid
    client.post(f"/api/sessions/{sid}/start", headers=h)
    for st, status in marks:
        r = client.post("/api/attendance/manual", json={"student_id": st, "session_id": sid, "status": status,
                                                        "reason": "roll call"}, headers=h)
        assert r.status_code == 201, r.text
    if end:
        client.post(f"/api/sessions/{sid}/end", headers=h)
    return sid


def test_percentage_uses_only_students_own_section(client, world):
    A1, A2, B1 = (world["students"][k].id for k in ("A1", "A2", "B1"))
    h1, h3 = world["h"]["f1"], world["h"]["f3"]
    c = world["course"].id
    _run(client, h1, c, world["A"].id, [(A1, "present"), (A2, "absent")])
    _run(client, h1, c, world["A"].id, [(A1, "present")])             # A2 unmarked -> not present
    _run(client, h1, c, world["A"].id, [], end=False)                   # active: not eligible
    _run(client, h1, c, world["A"].id, [], cancel=True)                 # cancelled: not eligible
    _run(client, h3, c, world["B"].id, [(B1, "present")])
    ha = world["h"]["admin"]
    get = lambda s: client.get(f"/api/attendance/percentage/{s}", headers=ha).json()
    assert get(A1) == {"student_id": A1, "eligible_sessions": 2, "attended_sessions": 2, "percentage": 100.0}
    assert get(A2)["eligible_sessions"] == 2 and get(A2)["percentage"] == 0.0
    assert get(B1) == {"student_id": B1, "eligible_sessions": 1, "attended_sessions": 1, "percentage": 100.0}


def test_zero_eligible_sessions_is_none_not_zero(client, world):
    r = client.get(f"/api/attendance/percentage/{world['students']['B2'].id}", headers=world["h"]["admin"]).json()
    assert r["eligible_sessions"] == 0 and r["percentage"] is None
    low = client.get("/api/attendance/low-attendance", headers=world["h"]["admin"]).json()
    assert all(s["percentage"] is not None for s in low["students"])


def test_course_filter_and_consistency_with_dashboard(client, world, db):
    other = Course(code="CS302", name="OS")
    db.add(other)
    db.flush()
    db.add(FacultyAssignment(faculty_id=world["users"]["f1"].id, course_id=other.id, section_id=world["A"].id))
    db.commit()
    A1 = world["students"]["A1"].id
    h1 = world["h"]["f1"]
    _run(client, h1, world["course"].id, world["A"].id, [(A1, "present")])
    _run(client, h1, other.id, world["A"].id, [(A1, "absent")])
    ha = world["h"]["admin"]
    assert client.get(f"/api/attendance/percentage/{A1}", headers=ha).json()["percentage"] == 50.0
    assert client.get(f"/api/attendance/percentage/{A1}?course_id={other.id}", headers=ha).json()["percentage"] == 0.0
    listed = {r["student_id"]: r for r in client.get("/api/attendance/percentages", headers=ha).json()}
    assert listed[A1]["percentage"] == 50.0
    ov = client.get("/api/analytics/overview", headers=ha).json()
    # section A: A1 50%, A2 0%, A3 0% (all have 2 eligible); section B has no sessions -> excluded from the average
    assert ov["students_with_eligible_sessions"] == 3
    assert ov["attendance_percentage_avg"] == round(50 / 3, 1)
