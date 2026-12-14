from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.security import require_staff
from app.database.database import get_db
from app.models.audit import AuditLog
from app.models.user import User
from app.services.timeutil import day_bounds_utc

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("/")
def list_audit(action: Optional[str] = None, record_type: Optional[str] = None, record_id: Optional[str] = None,
               actor_id: Optional[int] = None, date_from: Optional[date] = None, date_to: Optional[date] = None,
               skip: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=1000),
               db: Session = Depends(get_db), user: User = Depends(require_staff)):
    """Administrators see everything; faculty only see entries for actions they performed."""
    q = db.query(AuditLog)
    if user.role != "admin":
        q = q.filter(AuditLog.actor_id == user.id)
    elif actor_id:
        q = q.filter(AuditLog.actor_id == actor_id)
    if action:
        q = q.filter(AuditLog.action.like(f"{action}%"))
    if record_type:
        q = q.filter(AuditLog.record_type == record_type)
    if record_id:
        q = q.filter(AuditLog.record_id == record_id)
    if date_from:
        q = q.filter(AuditLog.timestamp >= day_bounds_utc(date_from)[0])
    if date_to:
        q = q.filter(AuditLog.timestamp < day_bounds_utc(date_to)[1])
    return [{"id": a.id, "actor_id": a.actor_id, "actor_email": a.actor_email, "action": a.action,
             "record_type": a.record_type, "record_id": a.record_id, "reason": a.reason,
             "policy_version": a.policy_version, "timestamp": a.timestamp, "details": a.details}
            for a in q.order_by(AuditLog.timestamp.desc(), AuditLog.id.desc()).offset(skip).limit(limit).all()]
