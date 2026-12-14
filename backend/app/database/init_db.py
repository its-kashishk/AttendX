"""Deprecated. Schema is managed by Alembic.

Use (inside the backend folder):   python -m app.cli migrate
"""
if __name__ == "__main__":
    raise SystemExit("init_db is deprecated. Run:  python -m app.cli migrate")
