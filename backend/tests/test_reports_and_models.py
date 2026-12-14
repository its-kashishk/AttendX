import io

import pytest

from conftest import make_session


def _many(client, world, n_sessions=25):
    h = world["h"]["f1"]
    A = [world["students"][k].id for k in ("A1", "A2", "A3")]
    for _ in range(n_sessions):
        sid = make_session(client, h, world["course"].id, world["A"].id)
        client.post(f"/api/sessions/{sid}/start", headers=h)
        for st in A:
            client.post("/api/attendance/manual", json={"student_id": st, "session_id": sid, "status": "present",
                                                        "reason": "roll call"}, headers=h)
        client.post(f"/api/sessions/{sid}/end", headers=h)
    return h, n_sessions * 3


def test_csv_has_names_metadata_and_all_rows(client, world):
    h, n = _many(client, world)
    r = client.get("/api/reports/attendance?format=csv", headers=h)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    lines = [l for l in r.text.splitlines() if l and not l.lstrip("\ufeff").startswith("# ")]
    assert len(lines) == n + 1                      # header + every row (75 > old 40-row PDF cap)
    assert "Student A1" in r.text and "CS301" in r.text and "# Rows" in r.text


def test_filters_are_applied(client, world):
    h, _ = _many(client, world, 3)
    sid = client.get("/api/sessions/", headers=h).json()[0]["id"]
    r = client.get(f"/api/attendance/?session_id={sid}", headers=h).json()
    assert len(r) == 3 and {x["session_id"] for x in r} == {sid}
    assert client.get(f"/api/attendance/?student_id={world['students']['A1'].id}", headers=h).json().__len__() == 3
    assert client.get("/api/attendance/?date_from=2000-01-01&date_to=2000-01-02", headers=h).json() == []
    assert client.get("/api/reports/attendance?format=csv&date_from=2026-02-02&date_to=2026-01-01", headers=h).status_code == 422


def test_xlsx_and_pdf_contain_every_row(client, world):
    h, n = _many(client, world)
    from openpyxl import load_workbook
    x = client.get("/api/reports/attendance?format=xlsx", headers=h)
    wb = load_workbook(io.BytesIO(x.content))
    assert wb["Attendance"].max_row == n + 1 and "Report info" in wb.sheetnames
    p = client.get("/api/reports/attendance?format=pdf", headers=h)
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    pdfplumber = pytest.importorskip("pdfplumber")
    with pdfplumber.open(io.BytesIO(p.content)) as pdf:
        text = "\n".join(pg.extract_text() or "" for pg in pdf.pages)
    assert text.count("Student A3") == n // 3


def test_daily_and_monthly_reports(client, world):
    from app.services.timeutil import local_today
    h, n = _many(client, world, 2)
    d = client.get("/api/attendance/daily", headers=h).json()
    assert d["date"] == local_today().isoformat() and d["present"] == n
    t = local_today()
    m = client.get(f"/api/attendance/monthly?year={t.year}&month={t.month}", headers=h).json()
    assert {s["college_id"]: s["percentage"] for s in m["students"]} == {"A1": 100.0, "A2": 100.0, "A3": 100.0}


def test_model_unavailable_blocks_enrollment_and_recognition(client, world):
    """No genuine model is installed in Phase 2: biometric operations must refuse, not fake results."""
    from app.services.ml_runtime import model_status
    if model_status()["status"] == "ready":
        pytest.skip("a genuine model is installed")
    h = world["h"]["admin"]
    img = "A" * 200
    r = client.post(f"/api/students/{world['students']['A1'].id}/enroll", json={"images": [img] * 3}, headers=h)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "model_unavailable"
    r = client.post("/api/recognition/recognize", json={"image": img}, headers=world["h"]["f1"])
    assert r.status_code == 503
    assert client.get("/health").json()["model"]["status"] == "model_unavailable"


def test_biometric_deletion_is_explicit_and_audited(client, world, db):
    from app.models import FaceTemplate
    sid = world["students"]["A1"].id
    db.add(FaceTemplate(student_id=sid, embedding=b"\x00" * 8, embedding_dim=2, model_version="x"))
    db.commit()
    h = world["h"]["admin"]
    assert client.request("DELETE", f"/api/students/{sid}/face-templates", json={"reason": "x"}, headers=h).status_code == 422
    r = client.request("DELETE", f"/api/students/{sid}/face-templates", json={"reason": "consent withdrawn"}, headers=h)
    assert r.json()["templates_deleted"] == 1
    assert client.request("DELETE", f"/api/students/{sid}/face-templates", json={"reason": "consent withdrawn"},
                          headers=world["h"]["f1"]).status_code == 403
    st = client.get(f"/api/students/{sid}/enrollment-status", headers=h).json()
    assert st["templates"] == 0 and "embedding" not in str(st)
