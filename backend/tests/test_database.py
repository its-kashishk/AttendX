import sqlite3

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.cli import HEAD_REVISION, current_revision, migrate_engine
from app.database.database import make_engine
from app.models import AttendanceRecord, Checkpoint, ClassSession
from conftest import BACKEND, make_session


def test_foreign_keys_enforced_on_connections(engine, db):
    with engine.connect() as c:
        assert c.execute(text("PRAGMA foreign_keys")).scalar() == 1
    db.add(AttendanceRecord(student_id=9999, session_id=9999, status="present", source="manual"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_duplicate_attendance_rejected(client, world):
    h = world["h"]["f1"]
    sid = make_session(client, h, world["course"].id, world["A"].id)
    client.post(f"/api/sessions/{sid}/start", headers=h)
    body = {"student_id": world["students"]["A1"].id, "session_id": sid, "status": "present", "reason": "roll call"}
    assert client.post("/api/attendance/manual", json=body, headers=h).status_code == 201
    assert client.post("/api/attendance/manual", json=body, headers=h).status_code == 409


def test_unique_checkpoint_sequence(world, db, client):
    sid = make_session(client, world["h"]["f1"], world["course"].id, world["A"].id)
    cs = db.get(ClassSession, sid)
    db.add(Checkpoint(session_id=sid, checkpoint_index=0, scheduled_at=cs.start_time))
    db.add(Checkpoint(session_id=sid, checkpoint_index=0, scheduled_at=cs.start_time))
    with pytest.raises(IntegrityError):
        db.commit()


def test_models_match_migrated_schema(engine):
    """The Alembic-built schema must equal the SQLAlchemy models (no drift)."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from app.database.database import Base
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], diff


def _legacy_db(path):
    c = sqlite3.connect(path)
    c.executescript((BACKEND / "tests/fixtures/legacy_schema_v1.sql").read_text())
    c.executescript("""
    insert into users values(1,'a@x.edu','$2b$04$abcdefghijklmnopqrstuuJ5e0OpD4xg4m9X1R1e8U5o0vCq2Wc6.','Admin','admin',1,'2026-01-01 00:00:00','2026-01-01 00:00:00');
    insert into users values(2,'f@x.edu','h','Fac','faculty',1,'2026-01-01 00:00:00','2026-01-01 00:00:00');
    insert into students values(1,'S1','Stu One','CSE','5','A',null,'active',1,'2026-01-01 00:00:00','2026-01-01 00:00:00','2026-01-01 00:00:00');
    insert into students values(2,'S2','Stu Two','CSE','5','B',null,'active',0,null,'2026-01-01 00:00:00','2026-01-01 00:00:00');
    insert into courses values(1,'CS1','DS','CSE','5','2026-01-01 00:00:00');
    insert into face_templates values(1,1,x'00000000',1,0.9,'2026-01-01 00:00:00','fallback-cpu-1');
    insert into class_sessions values(1,1,'A',2,'2026-01-02 10:00:00','2026-01-02 11:00:00','completed','webcam','2026-01-01 00:00:00');
    insert into class_sessions values(2,1,'A',2,'2026-01-03 10:00:00','2026-01-03 11:00:00','active','cctv','2026-01-01 00:00:00');
    insert into attendance_records values(1,1,1,'present','auto','2026-01-02 10:05:00',0.8,'LIVE');
    insert into checkpoints values(1,2,0,'2026-01-03 10:00:00',30,'completed');
    insert into checkpoint_observations values(1,2,1,1,'PRESENT_OBSERVED',0.9,'2026-01-03 10:00:00');
    insert into attendance_suggestions values(1,1,2,2,4,'PRESENT','x','approved',2,'2026-01-03 12:00:00','2026-01-03 00:00:00');
    insert into attendance_suggestions values(2,2,2,0,4,'REVIEW_REQUIRED','y','pending',null,null,'2026-01-03 00:00:00');
    insert into attendance_records values(2,1,2,'present','cctv_approved','2026-01-03 12:00:00',null,null);
    insert into audit_logs values(1,1,'a@x.edu','attendance.corrected','attendance','1','typo','v1','2026-01-01 00:00:00',null);
    """)
    c.commit()
    c.close()


def _counts(path):
    c = sqlite3.connect(path)
    out = {t: c.execute(f"select count(*) from {t}").fetchone()[0] for t in
           ("users", "students", "courses", "face_templates", "class_sessions", "attendance_records",
            "checkpoints", "checkpoint_observations", "attendance_suggestions", "audit_logs")}
    c.close()
    return out


def test_migration_preserves_legacy_data(tmp_path):
    path = tmp_path / "legacy.db"
    _legacy_db(path)
    before = _counts(path)
    eng = make_engine(f"sqlite:///{path.as_posix()}")
    assert current_revision(eng) == "legacy"
    assert migrate_engine(eng) == "legacy"
    assert current_revision(eng) == HEAD_REVISION
    eng.dispose()
    assert _counts(path) == before            # no row lost
    c = sqlite3.connect(path)
    assert c.execute("select hashed_password from users where id=1").fetchone()[0].startswith("$2b$04$")
    assert c.execute("select embedding from face_templates where id=1").fetchone()[0] == b"\x00" * 4
    assert c.execute("select s.name from students st join sections s on s.id=st.section_id where st.id=2").fetchone()[0] == "B"
    assert c.execute("select section_id is not null from class_sessions").fetchall() == [(1,), (1,)]
    assert c.execute("select count(*) from faculty_assignments where faculty_id=2").fetchone()[0] == 1
    assert c.execute("select source from attendance_records order by id").fetchall() == [("webcam",), ("cctv",)]
    assert c.execute("select approved_by, suggestion_id from attendance_records where id=2").fetchone() == (2, 1)
    assert c.execute("select review_status from attendance_suggestions order by id").fetchall() == [("APPROVED",), ("PENDING_REVIEW",)]
    assert c.execute("pragma foreign_key_check").fetchall() == []
    c.close()


def test_migration_is_idempotent(tmp_path):
    path = tmp_path / "legacy.db"
    _legacy_db(path)
    eng = make_engine(f"sqlite:///{path.as_posix()}")
    migrate_engine(eng)
    migrate_engine(eng)
    assert current_revision(eng) == HEAD_REVISION
    eng.dispose()


def test_migration_refuses_conflicting_legacy_data(tmp_path):
    path = tmp_path / "legacy.db"
    _legacy_db(path)
    c = sqlite3.connect(path)
    c.execute("insert into checkpoints values(2,2,0,'2026-01-03 10:00:00',30,'pending')")   # duplicate sequence
    c.commit()
    c.close()
    eng = make_engine(f"sqlite:///{path.as_posix()}")
    with pytest.raises(RuntimeError, match="duplicate checkpoint"):
        migrate_engine(eng)
    eng.dispose()


def test_cli_migrate_backs_up_and_restores_on_failure(tmp_path, monkeypatch):
    from app import cli
    from app.core import config
    path = tmp_path / "app.db"
    _legacy_db(path)
    c = sqlite3.connect(path)
    c.execute("insert into checkpoints values(2,2,0,'2026-01-03 10:00:00',30,'pending')")
    c.commit()
    c.close()
    dump = lambda: list(sqlite3.connect(path).iterdump())
    original = dump()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path.as_posix()}")
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "bk"))
    config.get_settings.cache_clear()
    try:
        assert cli.cmd_migrate(None) == 1
    finally:
        config.get_settings.cache_clear()
    assert dump() == original                            # restored: identical schema and rows
    assert list((tmp_path / "bk").glob("*.db"))          # backup kept
