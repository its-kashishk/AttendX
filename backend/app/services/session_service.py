"""Session lifecycle: scheduled -> active -> completed, scheduled|active -> cancelled.

Transitions use a conditional UPDATE (... WHERE status = <expected>) so two
concurrent requests cannot both succeed.
"""
from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models._common import utcnow
from app.models.session import ClassSession

TRANSITIONS = {
    "start": ({"scheduled"}, "active"),
    "end": ({"active"}, "completed"),
    "cancel": ({"scheduled", "active"}, "cancelled"),
}

# States in which attendance may be written, per source.
WRITABLE_STATES = {
    "webcam": {"active"},
    "manual": {"active"},
    "cctv": {"active", "completed"},   # CCTV suggestions are usually reviewed after class
}


def transition(db: Session, cs: ClassSession, action: str, reason: str | None = None) -> ClassSession:
    allowed_from, target = TRANSITIONS[action]
    if cs.status not in allowed_from:
        raise HTTPException(409, f"Cannot {action} a session whose status is '{cs.status}'. "
                                 f"Allowed from: {', '.join(sorted(allowed_from))}.")
    now = utcnow()
    values = {"status": target}
    if action == "start":
        values["started_at"] = now
    elif action == "end":
        values["ended_at"] = now
    elif action == "cancel":
        values["cancel_reason"] = reason
        values["ended_at"] = now
    res = db.execute(update(ClassSession).where(ClassSession.id == cs.id, ClassSession.status == cs.status)
                     .values(**values))
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Session status was changed by another request. Reload and try again.")
    db.refresh(cs)
    return cs


def ensure_writable(cs: ClassSession, source: str):
    allowed = WRITABLE_STATES[source]
    if cs.status not in allowed:
        raise HTTPException(409, f"Attendance ({source}) cannot be recorded while the session is "
                                 f"'{cs.status}'. Allowed: {', '.join(sorted(allowed))}.")
