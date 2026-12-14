"""Unknown-face event logging with privacy safeguards.

Only non-biometric metadata is persisted: never an image, crop, embedding or
candidate identity. Repeated frames of the same unknown person are collapsed by
a cooldown so a camera does not flood the table. Retention is enforced by an
explicit purge (administrator endpoint or ``python -m app.cli purge-unknown-faces``).
"""
from __future__ import annotations

import json
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models._common import utcnow
from app.models.unknown_face import UnknownFaceEvent
from app.services.audit_service import log_audit

LOG_STATUSES = {"unknown", "ambiguous"}


def _cooldown_seconds() -> int:
    return max(0, int(getattr(get_settings(), "UNKNOWN_FACE_COOLDOWN_SECONDS", 30)))


def retention_days() -> int:
    return max(1, int(getattr(get_settings(), "UNKNOWN_FACE_RETENTION_DAYS", 30)))


def log_event(db: Session, *, session_id: int | None, camera_source: str, result: dict,
              commit: bool = True) -> UnknownFaceEvent | None:
    """Record an unknown/ambiguous detection, or return None when suppressed.

    Suppressed cases: a status that is not unknown/ambiguous, missing similarity
    metadata, or a duplicate within the cooldown window for the same session and
    camera.  The caller decides whether to commit.
    """
    status = (result or {}).get("status")
    if status not in LOG_STATUSES:
        return None
    source = (camera_source or "unknown")[:80]
    match = result.get("match") or {}
    best = result.get("match_score")
    runner_up = match.get("runner_up_score")
    threshold = match.get("threshold")
    if best is None:
        return None
    cooldown = _cooldown_seconds()
    if cooldown > 0:
        since = utcnow() - timedelta(seconds=cooldown)
        duplicate = (db.query(UnknownFaceEvent.id)
                     .filter(UnknownFaceEvent.session_id == session_id,
                             UnknownFaceEvent.camera_source == source,
                             UnknownFaceEvent.status == status,
                             UnknownFaceEvent.detected_at >= since)
                     .first())
        if duplicate:
            return None
    details = json.dumps({
        "faces": int(result.get("face_count") or 0),
        "quality_status": result.get("quality_status"),
        "liveness_status": result.get("liveness_status"),
        "detector_version": result.get("detector_version"),
    }, sort_keys=True)
    event = UnknownFaceEvent(
        session_id=session_id,
        camera_source=source,
        status=status,
        best_score=float(best) if best is not None else None,
        runner_up_score=float(runner_up) if runner_up is not None else None,
        threshold=float(threshold) if threshold is not None else None,
        quality_status=result.get("quality_status"),
        liveness_status=result.get("liveness_status"),
        model_version=result.get("model_version"),
        details=details,
    )
    db.add(event)
    if commit:
        db.commit()
    return event


def list_events(db: Session, *, session_id: int | None = None, status: str | None = None,
                limit: int = 200) -> list[UnknownFaceEvent]:
    qry = db.query(UnknownFaceEvent)
    if session_id is not None:
        qry = qry.filter(UnknownFaceEvent.session_id == session_id)
    if status:
        if status not in LOG_STATUSES:
            raise HTTPException(422, "status must be 'unknown' or 'ambiguous'")
        qry = qry.filter(UnknownFaceEvent.status == status)
    return qry.order_by(UnknownFaceEvent.detected_at.desc()).limit(limit).all()


def stats(db: Session) -> dict:
    total = db.query(UnknownFaceEvent).count()
    by_status = {row[0]: row[1] for row in
                 db.query(UnknownFaceEvent.status, func.count(UnknownFaceEvent.id))
                 .group_by(UnknownFaceEvent.status).all()}
    since = utcnow() - timedelta(days=1)
    last_24h = db.query(UnknownFaceEvent).filter(UnknownFaceEvent.detected_at >= since).count()
    return {"total": total, "by_status": by_status, "last_24h": last_24h,
            "retention_days": retention_days(), "images_stored": False}


def purge_expired(db: Session, actor=None) -> int:
    """Delete events older than the retention window. Returns the row count."""
    cutoff = utcnow() - timedelta(days=retention_days())
    count = (db.query(UnknownFaceEvent)
             .filter(UnknownFaceEvent.detected_at < cutoff).delete(synchronize_session=False))
    log_audit(db, actor, "privacy.unknown_faces_purged", "unknown_face_event", None,
              details={"deleted": count, "retention_days": retention_days()})
    db.commit()
    return count


def acknowledge(db: Session, event_id: int, actor) -> UnknownFaceEvent:
    event = db.get(UnknownFaceEvent, event_id)
    if event is None:
        raise HTTPException(404, "Unknown-face event not found")
    event.acknowledged_by, event.acknowledged_at = actor.id, utcnow()
    log_audit(db, actor, "privacy.unknown_face_acknowledged", "unknown_face_event", event.id)
    db.commit()
    return event


def as_dict(event: UnknownFaceEvent, actor_name: str | None = None) -> dict:
    return {
        "id": event.id,
        "detected_at": event.detected_at,
        "session_id": event.session_id,
        "camera_source": event.camera_source,
        "status": event.status,
        "best_score": round(event.best_score, 4) if event.best_score is not None else None,
        "runner_up_score": round(event.runner_up_score, 4) if event.runner_up_score is not None else None,
        "threshold": event.threshold,
        "quality_status": event.quality_status,
        "liveness_status": event.liveness_status,
        "model_version": event.model_version,
        "details": json.loads(event.details) if event.details else None,
        "acknowledged_by": event.acknowledged_by,
        "acknowledged_by_name": actor_name,
        "acknowledged_at": event.acknowledged_at,
    }
