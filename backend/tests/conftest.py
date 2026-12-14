"""
Test configuration. SAFETY: tests NEVER touch backend/attendance.db.

* Environment variables are set BEFORE the application is imported, pointing
  the default engine at a throw-away file in a temporary directory.
* Every test gets its own brand-new SQLite file, built with the real Alembic
  migrations (so migrations are exercised on every run) and FK enforcement on.
* A guard aborts the whole run if the configured database is the real one.
"""
import os
import secrets
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
_TMP = Path(tempfile.mkdtemp(prefix="attendance-tests-"))
os.environ.update({
    "APP_ENV": "test",
    "SECRET_KEY": secrets.token_urlsafe(48),
    "DATABASE_URL": f"sqlite:///{(_TMP / 'session-default.db').as_posix()}",
    "BCRYPT_ROUNDS": "4",
    "BACKUP_DIR": str(_TMP / "backups"),
    "TEMP_UPLOAD_DIR": str(_TMP / "uploads"),
})
for p in (str(ROOT), str(BACKEND)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.config import DEFAULT_DB_PATH, get_settings  # noqa: E402

assert get_settings().sqlite_path != DEFAULT_DB_PATH.resolve(), "Refusing to run tests against the application database"

from app.auth.passwords import hash_password  # noqa: E402
from app.cli import migrate_engine  # noqa: E402
from app.database.database import get_db, make_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Course, FacultyAssignment, Section, Student, User  # noqa: E402
from app.services import rate_limit  # noqa: E402

PASSWORD = "Str0ng!Passw0rd"


@pytest.fixture
def engine(tmp_path):
    db_file = tmp_path / "test.db"
    assert db_file.resolve() != DEFAULT_DB_PATH.resolve()
    eng = make_engine(f"sqlite:///{db_file.as_posix()}")
    migrate_engine(eng)
    yield eng
    eng.dispose()          # only this test's own temporary file is affected


@pytest.fixture
def SessionTest(engine):
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


@pytest.fixture
def db(SessionTest):
    s = SessionTest()
    yield s
    s.close()


@pytest.fixture
def client(SessionTest):
    def _get_db():
        s = SessionTest()
        try:
            yield s
        finally:
            s.close()
    app.dependency_overrides[get_db] = _get_db
    rate_limit.reset_all()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login(client, email, password=PASSWORD):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def world(db, client):
    """admin, two faculty, two sections, one course, assignments, students, a student account."""
    c = Course(code="CS301", name="Data Structures", branch="CSE", semester="5")
    a = Section(branch="CSE", semester="5", name="A")
    b = Section(branch="CSE", semester="5", name="B")
    db.add_all([c, a, b])
    db.flush()
    studs = {}
    for cid, sec in (("A1", a), ("A2", a), ("A3", a), ("B1", b), ("B2", b)):
        st = Student(college_id=cid, full_name=f"Student {cid}", branch="CSE", semester="5", section=sec.name,
                     section_id=sec.id, enrollment_status="active")
        db.add(st)
        studs[cid] = st
    db.flush()
    users = {}
    for key, role, extra in (("admin", "admin", {}), ("f1", "faculty", {}), ("f2", "faculty", {}),
                             ("f3", "faculty", {}), ("sA1", "student", {"student_id": studs["A1"].id})):
        u = User(email=f"{key.lower()}@college.edu", full_name=key.upper(), role=role,
                 hashed_password=hash_password(PASSWORD), is_active=True, **extra)
        db.add(u)
        users[key] = u
    db.flush()
    # f1 and f2 both teach CS301 to section A; f3 teaches it to section B.
    db.add_all([FacultyAssignment(faculty_id=users["f1"].id, course_id=c.id, section_id=a.id),
                FacultyAssignment(faculty_id=users["f2"].id, course_id=c.id, section_id=a.id),
                FacultyAssignment(faculty_id=users["f3"].id, course_id=c.id, section_id=b.id)])
    db.commit()
    h = {k: login(client, f"{k.lower()}@college.edu") for k in users}
    return {"course": c, "A": a, "B": b, "students": studs, "users": users, "h": h}


def make_session(client, headers, course_id, section_id, start=None, minutes=60, **extra):
    from datetime import datetime, timedelta, timezone
    start = start or datetime.now(timezone.utc) - timedelta(minutes=5)
    body = {"course_id": course_id, "section_id": section_id, "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=minutes)).isoformat(), **extra}
    r = client.post("/api/sessions/", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]
