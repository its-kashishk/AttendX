"""
Database engine and session factory.

* SQLite paths are resolved relative to the backend folder (not the current
  working directory), so the app always opens backend/attendance.db.
* Foreign-key enforcement (PRAGMA foreign_keys=ON) is switched on for EVERY
  SQLite connection.
"""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import get_settings

Base = declarative_base()


def _normalised_url(url: str, settings) -> str:
    if settings.is_sqlite and settings.sqlite_path is not None and url == settings.DATABASE_URL:
        return f"sqlite:///{settings.sqlite_path.as_posix()}"
    return url


def make_engine(url: str | None = None) -> Engine:
    settings = get_settings()
    url = _normalised_url(url or settings.DATABASE_URL, settings)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    eng = create_engine(url, connect_args=connect_args, future=True)
    if url.startswith("sqlite"):
        event.listen(eng, "connect", _sqlite_on_connect)
    return eng


def _sqlite_on_connect(dbapi_conn, _record):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA busy_timeout=5000")
    cur.close()


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
