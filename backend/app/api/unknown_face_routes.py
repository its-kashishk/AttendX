"""Unknown-face review endpoints (metadata only; no images or embeddings).

Staff may list events and acknowledge them for follow-up. Purging expired
records is an administrator action and is audited. Events carry no snapshot and
no candidate student identity, so a review is a prompt for human observation,
not a biometric record.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.security import require_admin, require_staff
from app.database.database import get_db
from app.models.unknown_face import UnknownFaceEvent
from app.models.user import User
from app.services import unknown_face_service as svc

router = APIRouter(prefix="/api/unknown-faces", tags=["unknown-faces"])


def _actor_names(db: Session, rows: list[UnknownFaceEvent]) -> dict[int, str]:
    ids = [r.acknowledged_by for r in rows if r.acknowledged_by]
    if not ids:
        return {}
    return {u.id: u.full_name for u in db.query(User).filter(User.id.in_(ids))}


@router.get("/")
def list_events(session_id: Optional[int] = None, status: Optional[str] = None,
                limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db),
                user: User = Depends(require_staff)):
    rows = svc.list_events(db, session_id=session_id, status=status, limit=limit)
    names = _actor_names(db, rows)
    return [svc.as_dict(r, names.get(r.acknowledged_by)) for r in rows]


@router.get("/stats")
def event_stats(db: Session = Depends(get_db), user: User = Depends(require_staff)):
    return svc.stats(db)


@router.post("/{event_id}/acknowledge")
def acknowledge(event_id: int, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    event = svc.acknowledge(db, event_id, user)
    return svc.as_dict(event, user.full_name)


@router.delete("/purge")
def purge(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return {"deleted": svc.purge_expired(db, admin),
            "retention_days": svc.retention_days()}
