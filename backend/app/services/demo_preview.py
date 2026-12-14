"""In-memory PAD+face demo preview store.

SAFETY: this module never writes to the attendance database, never creates
attendance records, and never marks PAD as validated. It exists only for local
mentor demonstrations. All state is process-local and lost on restart.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from threading import Lock
from typing import Any

_MAX_ROWS = 200
_lock = Lock()
_rows: deque[dict[str, Any]] = deque(maxlen=_MAX_ROWS)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def reset() -> None:
    with _lock:
        _rows.clear()


def rows() -> list[dict[str, Any]]:
    with _lock:
        return list(_rows)


def record(entry: dict[str, Any]) -> dict[str, Any]:
    row = {
        "id": f"demo-{int(datetime.now(timezone.utc).timestamp() * 1000)}-{len(_rows)+1}",
        "created_at": _now(),
        **entry,
    }
    with _lock:
        _rows.appendleft(row)
    return row


def summary() -> dict[str, Any]:
    items = rows()
    return {
        "count": len(items),
        "present_preview": sum(1 for r in items if r.get("preview_status") == "present_preview"),
        "blocked": sum(1 for r in items if r.get("preview_status") != "present_preview"),
        "storage": "in_memory_only",
        "persisted": False,
        "db_written": False,
    }
