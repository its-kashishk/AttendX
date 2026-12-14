"""
Administrative command-line tool.  Run from inside the `backend` folder:

    python -m app.cli init-env        create backend/.env with a new random SECRET_KEY (never overwrites)
    python -m app.cli migrate         back up the database, then apply schema migrations
    python -m app.cli backup          make a timestamped copy of the database
    python -m app.cli create-admin    create the first administrator (prompts for password)
    python -m app.cli check           verify configuration, database and migration state

Optional fictitious demo data lives in scripts/seed_demo.py (requires --confirm, empty DB only).

Nothing in this tool ever deletes or resets the application database.
"""
from __future__ import annotations

import argparse
import getpass
import secrets
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from app.core.config import BACKEND_DIR, ENV_FILE, ConfigError, get_settings_unvalidated

HEAD_REVISION = "0003_unknown_faces"
LEGACY_TABLES = {"users", "students", "courses", "class_sessions", "attendance_records"}


# ----------------------------------------------------------------------------- env
def cmd_init_env(_args) -> int:
    if ENV_FILE.exists():
        print(f"[OK] {ENV_FILE} already exists - left unchanged.")
        return 0
    example = BACKEND_DIR / ".env.example"
    text = example.read_text(encoding="utf-8") if example.exists() else ""
    secret = secrets.token_urlsafe(48)
    lines, found = [], False
    for line in text.splitlines():
        if line.startswith("SECRET_KEY="):
            lines.append(f"SECRET_KEY={secret}")
            found = True
        else:
            lines.append(line)
    if not found:
        lines.append(f"SECRET_KEY={secret}")
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] Created {ENV_FILE} with a newly generated SECRET_KEY (value not shown).")
    return 0


# -------------------------------------------------------------------------- backup
def _db_path() -> Path | None:
    return get_settings_unvalidated().sqlite_path


def backup_database(label: str = "manual") -> Path | None:
    s = get_settings_unvalidated()
    src = s.sqlite_path
    if src is None or not src.exists():
        return None
    dest_dir = Path(s.BACKUP_DIR)
    if not dest_dir.is_absolute():
        dest_dir = BACKEND_DIR / dest_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = dest_dir / f"{src.stem}-{label}-{stamp}.db"
    with sqlite3.connect(str(src)) as s_conn, sqlite3.connect(str(dest)) as d_conn:
        s_conn.backup(d_conn)        # consistent copy even if the app is running
    with sqlite3.connect(str(dest)) as chk:
        if chk.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError(f"Backup {dest} failed its integrity check")
    return dest


def cmd_backup(_args) -> int:
    dest = backup_database("manual")
    if dest is None:
        print("[INFO] No database file exists yet - nothing to back up.")
        return 0
    print(f"[OK] Backup written to {dest}")
    return 0


# ------------------------------------------------------------------------- migrate
def _alembic_config(connection=None):
    from alembic.config import Config
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    if connection is not None:
        cfg.attributes["connection"] = connection
        cfg.attributes["skip_logging"] = True
    return cfg


def current_revision(engine) -> str | None:
    from sqlalchemy import inspect, text
    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
        if "alembic_version" not in tables:
            return "legacy" if LEGACY_TABLES.issubset(tables) else None
        row = conn.execute(text("SELECT version_num FROM alembic_version")).fetchone()
        return row[0] if row else None


def migrate_engine(engine) -> str:
    """Bring a database to HEAD. Stamps legacy (pre-Alembic) databases at the baseline first."""
    from alembic import command
    state = current_revision(engine)
    with engine.connect() as conn:
        cfg = _alembic_config(conn)
        if state == "legacy":
            command.stamp(cfg, "0001_baseline")
        command.upgrade(cfg, "head")
        conn.commit()
        # PRAGMA foreign_keys cannot change inside a transaction, so re-enable it only now,
        # then drop pooled connections so every later connection runs the FK-ON connect hook.
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    engine.dispose()
    return state or "empty"


def cmd_migrate(_args) -> int:
    s = get_settings_unvalidated()
    path = s.sqlite_path
    from app.database.database import make_engine
    backup = None
    existed = path is not None and path.exists() and path.stat().st_size > 0
    probe = make_engine()
    state = current_revision(probe)
    probe.dispose()
    if state == HEAD_REVISION:
        print(f"[OK] Database schema is already up to date ({HEAD_REVISION}). Nothing to do.")
        return 0
    if existed:
        backup = backup_database("pre-migration")
        print(f"[OK] Backup written to {backup}")
    engine = make_engine()
    try:
        before = migrate_engine(engine)
    except Exception as exc:  # restore the untouched copy
        engine.dispose()
        if backup is not None and path is not None:
            shutil.copy2(backup, path)
            print(f"[ERROR] Migration failed and the database was restored from {backup}")
        print(f"[ERROR] {exc}")
        return 1
    engine.dispose()
    print(f"[OK] Database schema is up to date (was: {before}, now: {HEAD_REVISION}).")
    return 0


# --------------------------------------------------------------------- create-admin
def cmd_create_admin(args) -> int:
    from app.auth.passwords import hash_password, password_problems
    from app.database.database import SessionLocal
    from app.models import User
    db = SessionLocal()
    try:
        email = (args.email or input("Admin email: ")).strip().lower()
        name = (args.name or input("Full name: ")).strip()
        if not email or "@" not in email or not name:
            print("[ERROR] A valid email and name are required.")
            return 1
        if db.query(User).filter(User.email == email).first():
            print("[ERROR] A user with that email already exists. Nothing changed.")
            return 1
        pw = getpass.getpass("Password (input hidden): ")
        if pw != getpass.getpass("Repeat password: "):
            print("[ERROR] Passwords do not match.")
            return 1
        problems = password_problems(pw)
        if problems:
            print("[ERROR] " + " ".join(problems))
            return 1
        db.add(User(email=email, full_name=name, role="admin", hashed_password=hash_password(pw), is_active=True))
        db.commit()
        print(f"[OK] Administrator {email} created.")
        return 0
    finally:
        db.close()


# ----------------------------------------------------------------------------- check
# Accounts created by the ORIGINAL project's seed script with publicly documented passwords.
_OLD_DEMO_ACCOUNTS = {"admin@college.edu": "Admin@123", "faculty1@college.edu": "Faculty@123",
                      "faculty2@college.edu": "Faculty@123"}


def _warn_demo_passwords():
    from app.auth.passwords import verify_password
    from app.database.database import SessionLocal
    from app.models import User
    db = SessionLocal()
    try:
        for email, pw in _OLD_DEMO_ACCOUNTS.items():
            u = db.query(User).filter(User.email == email, User.is_active.is_(True)).first()
            if u and verify_password(pw, u.hashed_password):
                print(f"[WARN] {email} still uses the publicly known demo password. Change it (Settings) "
                      "or deactivate the account (Administration).")
    finally:
        db.close()


def cmd_check(_args) -> int:
    ok = True
    try:
        from app.core.config import get_settings
        s = get_settings()
        print(f"[OK] Configuration loaded (APP_ENV={s.APP_ENV}); SECRET_KEY present and not a known default.")
    except (ConfigError, ValueError) as exc:
        print(f"[ERROR] {exc}")
        return 1
    path = s.sqlite_path
    print(f"[INFO] Database file: {path}")
    from app.database.database import make_engine
    engine = make_engine()
    state = current_revision(engine)
    if state != HEAD_REVISION:
        print(f"[ERROR] Database schema is '{state}', expected '{HEAD_REVISION}'. Run:  python -m app.cli migrate")
        ok = False
    else:
        print("[OK] Database schema is current.")
        from sqlalchemy import text
        with engine.connect() as conn:
            fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
            admins = conn.execute(text("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1")).scalar()
        print(f"[{'OK' if fk == 1 else 'ERROR'}] SQLite foreign keys enforced: {bool(fk)}")
        ok = ok and fk == 1
        if admins == 0:
            print("[WARN] No active administrator. Run:  python -m app.cli create-admin")
        _warn_demo_passwords()
    return 0 if ok else 1


# ---------------------------------------------------------------- privacy retention
def cmd_purge_unknown_faces(_args) -> int:
    from app.database.database import SessionLocal
    from app.services import unknown_face_service as svc
    db = SessionLocal()
    try:
        deleted = svc.purge_expired(db)
        print(f"[OK] Deleted {deleted} unknown-face event(s) older than {svc.retention_days()} day(s).")
        return 0
    finally:
        db.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-env").set_defaults(fn=cmd_init_env)
    sub.add_parser("migrate").set_defaults(fn=cmd_migrate)
    sub.add_parser("backup").set_defaults(fn=cmd_backup)
    ca = sub.add_parser("create-admin")
    ca.add_argument("--email")
    ca.add_argument("--name")
    ca.set_defaults(fn=cmd_create_admin)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    sub.add_parser("purge-unknown-faces").set_defaults(fn=cmd_purge_unknown_faces)
    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except ConfigError as exc:
        print(f"[ERROR] {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
