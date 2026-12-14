from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.security import require_admin, require_staff
from app.database.database import get_db
from app.models.user import User
from app.services import settings_service
from app.services.audit_service import log_audit

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsIn(BaseModel):
    recognition_threshold: float | None = None
    low_attendance_threshold: float | None = None


@router.get("/")
def get_all(db: Session = Depends(get_db), user: User = Depends(require_staff)):
    return {"values": settings_service.all_values(db),
            "limits": {k: {"min": v[1], "max": v[2], "description": v[3]} for k, v in settings_service.SPEC.items()}}


@router.put("/")
def update(payload: SettingsIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    changes = {}
    for k, v in payload.model_dump(exclude_none=True).items():
        try:
            old, new = settings_service.set_value(db, k, v, admin)
        except ValueError as e:
            db.rollback()
            raise HTTPException(422, str(e))
        changes[k] = {"old": old, "new": new}
    if changes:
        log_audit(db, admin, "settings.updated", "setting", ",".join(changes), details=changes)
    db.commit()
    return {"values": settings_service.all_values(db)}
