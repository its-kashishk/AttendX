from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.auth.security import get_current_user, require_staff
from app.database.database import get_db
from app.models.course import Course, Section
from app.models.session import ClassSession
from app.models.user import User
from app.services.audit_service import log_audit
from app.services.checkpoint_service import parse_offsets
from app.services.scope import get_managed_session, get_visible_session, is_assigned, visible_sessions
from app.services.session_service import transition

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def to_utc_naive(dt: datetime) -> datetime:
    """Timezone-aware input is converted to UTC; naive input is assumed to already be UTC."""
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


class SessionCreate(BaseModel):
    course_id: int
    section_id: int
    start_time: datetime
    end_time: datetime
    attendance_mode: str = "webcam"
    faculty_id: Optional[int] = None          # admin only: whom the session belongs to
    checkpoint_offsets: str = "0,10,20,30"
    checkpoint_window_seconds: int = Field(30, ge=10, le=300)
    min_positive_checkpoints: int = Field(2, ge=1, le=8)

    @field_validator("attendance_mode")
    @classmethod
    def _mode(cls, v):
        if v not in ("webcam", "cctv", "manual"):
            raise ValueError("attendance_mode must be webcam, cctv or manual")
        return v


class CancelIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


def session_out(cs: ClassSession) -> dict:
    return {"id": cs.id, "course_id": cs.course_id, "course_code": cs.course.code if cs.course else None,
            "course_name": cs.course.name if cs.course else None, "section_id": cs.section_id,
            "section": cs.section, "section_label": cs.section_ref.label if cs.section_ref else cs.section,
            "faculty_id": cs.faculty_id, "start_time": cs.start_time, "end_time": cs.end_time,
            "started_at": cs.started_at, "ended_at": cs.ended_at, "status": cs.status,
            "cancel_reason": cs.cancel_reason, "attendance_mode": cs.attendance_mode,
            "checkpoint_offsets": cs.checkpoint_offsets, "checkpoint_window_seconds": cs.checkpoint_window_seconds,
            "min_positive_checkpoints": cs.min_positive_checkpoints, "policy_version": cs.policy_version,
            "created_at": cs.created_at}


@router.get("/")
def list_sessions(status: Optional[str] = None, course_id: Optional[int] = None, section_id: Optional[int] = None,
                  limit: int = Query(200, ge=1, le=1000),
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = visible_sessions(db, user)
    if status:
        q = q.filter(ClassSession.status == status)
    if course_id:
        q = q.filter(ClassSession.course_id == course_id)
    if section_id:
        q = q.filter(ClassSession.section_id == section_id)
    return [session_out(s) for s in q.order_by(ClassSession.start_time.desc()).limit(limit).all()]


@router.get("/{session_id}")
def get_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return session_out(get_visible_session(db, user, session_id))


@router.post("/", status_code=201)
def create_session(payload: SessionCreate, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    if db.get(Course, payload.course_id) is None:
        raise HTTPException(422, "Course does not exist")
    sec = db.get(Section, payload.section_id)
    if sec is None:
        raise HTTPException(422, "Section does not exist")
    start, end = to_utc_naive(payload.start_time), to_utc_naive(payload.end_time)
    if end <= start:
        raise HTTPException(422, "end_time must be after start_time")
    if (end - start).total_seconds() > 8 * 3600:
        raise HTTPException(422, "A session cannot be longer than 8 hours")
    offsets = parse_offsets(payload.checkpoint_offsets)
    if payload.min_positive_checkpoints > len(offsets):
        raise HTTPException(422, "min_positive_checkpoints cannot exceed the number of checkpoints")
    if user.role == "admin":
        owner_id = payload.faculty_id
        owner = db.get(User, owner_id) if owner_id else None
        if owner is None or owner.role != "faculty" or not owner.is_active:
            raise HTTPException(422, "Administrators must choose an active faculty member (faculty_id) to own the session")
    else:
        if payload.faculty_id not in (None, user.id):
            raise HTTPException(403, "Faculty can only create sessions for themselves")
        owner = user
    if not is_assigned(db, owner, payload.course_id, payload.section_id):
        raise HTTPException(403, "The faculty member is not assigned to this course and section")
    cs = ClassSession(course_id=payload.course_id, section_id=sec.id, section=sec.name, faculty_id=owner.id,
                      start_time=start, end_time=end, status="scheduled", attendance_mode=payload.attendance_mode,
                      checkpoint_offsets=",".join(str(o) for o in offsets),
                      checkpoint_window_seconds=payload.checkpoint_window_seconds,
                      min_positive_checkpoints=payload.min_positive_checkpoints)
    db.add(cs)
    db.flush()
    log_audit(db, user, "session.created", "session", cs.id,
              details={"course_id": cs.course_id, "section_id": cs.section_id, "owner": owner.id})
    db.commit()
    db.refresh(cs)
    return session_out(cs)


@router.post("/{session_id}/start")
def start_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = transition(db, get_managed_session(db, user, session_id), "start")
    log_audit(db, user, "session.started", "session", cs.id, commit=True)
    return session_out(cs)


@router.post("/{session_id}/end")
def end_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = transition(db, get_managed_session(db, user, session_id), "end")
    log_audit(db, user, "session.completed", "session", cs.id, commit=True)
    return session_out(cs)


@router.post("/{session_id}/cancel")
def cancel_session(session_id: int, payload: CancelIn, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = transition(db, get_managed_session(db, user, session_id), "cancel", reason=payload.reason)
    log_audit(db, user, "session.cancelled", "session", cs.id, reason=payload.reason, commit=True)
    return session_out(cs)
