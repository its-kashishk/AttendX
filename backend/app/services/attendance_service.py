"""Attendance writes and the single, shared attendance-percentage calculation."""
from collections import defaultdict
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import and_, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models._common import utcnow
from app.models.attendance import ATTENDANCE_STATUSES, AttendanceRecord
from app.models.session import ClassSession
from app.models.student import Student
from app.services.session_service import ensure_writable


def write_attendance(db: Session, *, session: ClassSession, student: Student, status: str, source: str,
                     actor=None, match_score=None, liveness_status=None, model_version=None,
                     approved_by=None, suggestion_id=None, policy_version=None) -> AttendanceRecord:
    """Validates and stages (does not commit) a new final attendance record."""
    if status not in ATTENDANCE_STATUSES:
        raise HTTPException(422, "status must be 'present' or 'absent'")
    ensure_writable(session, source)
    if student.enrollment_status != "active":
        raise HTTPException(409, "Student is not active")
    if session.section_id is None or student.section_id != session.section_id:
        raise HTTPException(409, "Student does not belong to this session's section")
    if db.query(AttendanceRecord.id).filter(AttendanceRecord.student_id == student.id,
                                            AttendanceRecord.session_id == session.id).first():
        raise HTTPException(409, "Duplicate attendance: already recorded for this session")
    now = utcnow()
    rec = AttendanceRecord(
        student_id=student.id, session_id=session.id, status=status, source=source,
        marked_by={"webcam": "auto", "manual": "manual", "cctv": "cctv_approved"}[source],
        recorded_by=actor.id if actor else None, approved_by=approved_by,
        approved_at=now if approved_by else None, suggestion_id=suggestion_id, policy_version=policy_version,
        model_version=model_version, match_score=match_score, liveness_status=liveness_status, timestamp=now)
    db.add(rec)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate attendance: already recorded for this session")
    return rec


def compute_percentages(db: Session, students: list[Student], course_id: int | None = None,
                        date_from: datetime | None = None, date_to: datetime | None = None) -> dict:
    """
    Attendance % = attended eligible sessions / eligible completed sessions x 100.

    Eligible session for a student: status == 'completed', same section as the student,
    and (optionally) the given course / planned-start date range. Cancelled, scheduled and
    active sessions are never counted. percentage is None when there are no eligible sessions.
    """
    section_ids = {s.section_id for s in students if s.section_id}
    conds = [ClassSession.status == "completed", ClassSession.section_id.in_(section_ids or {-1})]
    if course_id:
        conds.append(ClassSession.course_id == course_id)
    if date_from:
        conds.append(ClassSession.start_time >= date_from)
    if date_to:
        conds.append(ClassSession.start_time < date_to)
    eligible = dict(db.query(ClassSession.section_id, func.count(ClassSession.id))
                    .filter(and_(*conds)).group_by(ClassSession.section_id).all())
    attended = defaultdict(int)
    ids = [s.id for s in students]
    if ids:
        rows = (db.query(AttendanceRecord.student_id, func.count(AttendanceRecord.id))
                .join(ClassSession, ClassSession.id == AttendanceRecord.session_id)
                .join(Student, Student.id == AttendanceRecord.student_id)
                .filter(and_(*conds), AttendanceRecord.status == "present",
                        AttendanceRecord.student_id.in_(ids), Student.section_id == ClassSession.section_id)
                .group_by(AttendanceRecord.student_id).all())
        attended.update(dict(rows))
    out = {}
    for s in students:
        e = eligible.get(s.section_id, 0) if s.section_id else 0
        a = attended.get(s.id, 0)
        out[s.id] = {"eligible_sessions": e, "attended_sessions": a,
                     "percentage": round(a / e * 100, 2) if e else None}
    return out
