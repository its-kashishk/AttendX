from datetime import datetime, timezone


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite has no timezone type; all stored times are UTC)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
