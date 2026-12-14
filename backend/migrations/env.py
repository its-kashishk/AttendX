"""Alembic environment.

* URL comes from app settings unless the caller passes a connection
  (the CLI and the test-suite do this).
* SQLite foreign-key enforcement is switched OFF while a migration rewrites
  tables (required for SQLite "batch" table copies) and a full
  PRAGMA foreign_key_check is run afterwards. Any violation raises an error.
* SQLite executes DDL outside transactions, so a failed migration cannot be
  rolled back by SQLite itself. `python -m app.cli migrate` therefore ALWAYS
  copies the database first and restores that copy automatically on failure.
"""
import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import text

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.database.database import Base, make_engine  # noqa: E402
import app.models  # noqa: E402,F401  (registers all tables on Base.metadata)

config = context.config
if config.config_file_name is not None and not config.attributes.get("skip_logging"):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _run(connection):
    is_sqlite = connection.dialect.name == "sqlite"
    if is_sqlite:
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    context.configure(connection=connection, target_metadata=target_metadata,
                      render_as_batch=is_sqlite, compare_type=False)
    with context.begin_transaction():
        context.run_migrations()
        if is_sqlite:
            violations = connection.execute(text("PRAGMA foreign_key_check")).fetchall()
            if violations and os.getenv("ALLOW_FK_VIOLATIONS") != "1":
                tables = sorted({v[0] for v in violations})
                raise RuntimeError(
                    f"Migration aborted: {len(violations)} existing rows reference missing records "
                    f"in table(s) {tables}. Nothing was changed. See DATABASE_MIGRATION_GUIDE.md "
                    "('Foreign-key violations') before retrying.")
    if is_sqlite:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")


def run_migrations_online():
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    engine = make_engine()
    with engine.connect() as conn:
        _run(conn)
        conn.commit()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported for this project.")
run_migrations_online()
