"""Persistent admin-managed settings stored in app_settings."""
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models._common import utcnow
from app.models.audit import AppSetting

# key -> (type, min, max, description)
SPEC = {
    "recognition_threshold": (float, 0.30, 0.95, "Cosine-similarity threshold for accepting a face match"),
    "low_attendance_threshold": (float, 1.0, 100.0, "Percentage below which a student is flagged"),
}


def defaults() -> dict:
    s = get_settings()
    return {"recognition_threshold": s.RECOGNITION_THRESHOLD, "low_attendance_threshold": s.LOW_ATTENDANCE_THRESHOLD}


def get_value(db: Session, key: str):
    typ = SPEC[key][0]
    row = db.get(AppSetting, key)
    return typ(row.value) if row else defaults()[key]


def all_values(db: Session) -> dict:
    return {k: get_value(db, k) for k in SPEC}


def set_value(db: Session, key: str, value, actor) -> tuple:
    if key not in SPEC:
        raise ValueError(f"Unknown setting '{key}'")
    typ, lo, hi, _ = SPEC[key]
    v = typ(value)
    if not lo <= v <= hi:
        raise ValueError(f"{key} must be between {lo} and {hi}")
    old = get_value(db, key)
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=str(v))
        db.add(row)
    row.value, row.updated_by, row.updated_at = str(v), actor.id, utcnow()
    return old, v
