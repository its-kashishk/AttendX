"""Dashboard analytics. Every number is a database query, scoped to the caller.

Definitions (also shown in PROJECT_STATUS.md):
* present_today   : distinct students with a 'present' record in a session that starts today (local time)
* absent_today    : for sessions COMPLETED today, active students of the session's section
                    without a 'present' record (unmarked students count as not present)
* attendance %    : services.attendance_service.compute_percentages (eligible completed sessions only)
Section membership is the student's CURRENT section; historical moves are not tracked.
"""
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.security import require_staff
from app.database.database import get_db
from app.models.attendance import AttendanceRecord, AttendanceSuggestion
from app.models.course import Section
from app.models.session import ClassSession
from app.models.student import Student
from app.models.user import User
from app.services import settings_service
from app.services.attendance_service import compute_percentages
from app.services.scope import session_filter, visible_students
from app.services.timeutil import day_bounds_utc, local_today, to_local

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _students(db, user, section_id=None):
    q = visible_students(db, user).filter(Student.enrollment_status == "active")
    if section_id:
        q = q.filter(Student.section_id == section_id)
    return q.all()


def _sessions(db, user, course_id=None, section_id=None):
    q = db.query(ClassSession).filter(session_filter(db, user))
    if course_id:
        q = q.filter(ClassSession.course_id == course_id)
    if section_id:
        q = q.filter(ClassSession.section_id == section_id)
    return q


def _day_counts(db, user, d: date, course_id, section_id, section_sizes):
    start, end = day_bounds_utc(d)
    sess = _sessions(db, user, course_id, section_id).filter(ClassSession.start_time >= start,
                                                              ClassSession.start_time < end).all()
    ids = [s.id for s in sess]
    present_by_session = dict(db.query(AttendanceRecord.session_id, func.count(AttendanceRecord.id))
                              .filter(AttendanceRecord.session_id.in_(ids or [-1]), AttendanceRecord.status == "present")
                              .group_by(AttendanceRecord.session_id).all())
    present_students = db.query(func.count(func.distinct(AttendanceRecord.student_id))).filter(
        AttendanceRecord.session_id.in_(ids or [-1]), AttendanceRecord.status == "present").scalar() or 0
    absent = sum(max(section_sizes.get(s.section_id, 0) - present_by_session.get(s.id, 0), 0)
                 for s in sess if s.status == "completed")
    return {"present": sum(present_by_session.values()), "present_students": present_students, "absent": absent,
            "sessions": len(sess)}


def _section_sizes(db, user):
    return dict(db.query(Student.section_id, func.count(Student.id)).filter(Student.enrollment_status == "active")
                .group_by(Student.section_id).all())


@router.get("/overview")
def overview(course_id: Optional[int] = None, section_id: Optional[int] = None, db: Session = Depends(get_db),
             user: User = Depends(require_staff)):
    studs_all = visible_students(db, user)
    if section_id:
        studs_all = studs_all.filter(Student.section_id == section_id)
    active = [s for s in studs_all.all() if s.enrollment_status == "active"]
    total = studs_all.count()
    today = _day_counts(db, user, local_today(), course_id, section_id, _section_sizes(db, user))
    sess = _sessions(db, user, course_id, section_id)
    active_sessions = sess.filter(ClassSession.status == "active").all()
    pending = (db.query(func.count(AttendanceSuggestion.id))
               .join(ClassSession, ClassSession.id == AttendanceSuggestion.session_id)
               .filter(session_filter(db, user), AttendanceSuggestion.review_status.in_(["PENDING_REVIEW", "NEEDS_MANUAL_CHECK"])))
    if course_id:
        pending = pending.filter(ClassSession.course_id == course_id)
    if section_id:
        pending = pending.filter(ClassSession.section_id == section_id)
    pct = compute_percentages(db, active, course_id=course_id)
    values = [v["percentage"] for v in pct.values() if v["percentage"] is not None]
    thr = settings_service.get_value(db, "low_attendance_threshold")
    return {
        "total_students": total, "active_students": len(active),
        "present_today": today["present_students"], "absent_today": today["absent"],
        "sessions_today": today["sessions"], "today_attendance": today["present"],
        "active_sessions": len(active_sessions),
        "active_session": ({"id": active_sessions[0].id, "section": active_sessions[0].section}
                           if active_sessions else None),
        "total_sessions": sess.count(), "pending_approvals": pending.scalar() or 0,
        "low_attendance_threshold": thr,
        "low_attendance_count": sum(1 for v in values if v < thr),
        "students_with_eligible_sessions": len(values),
        "attendance_percentage_avg": round(sum(values) / len(values), 1) if values else None,
    }


@router.get("/trends")
def trends(days: int = Query(7, ge=1, le=90), course_id: Optional[int] = None, section_id: Optional[int] = None,
           db: Session = Depends(get_db), user: User = Depends(require_staff)):
    sizes = _section_sizes(db, user)
    today = local_today()
    out = []
    for i in range(days):
        d = today - timedelta(days=days - 1 - i)
        c = _day_counts(db, user, d, course_id, section_id, sizes)
        out.append({"date": d.isoformat(), "present": c["present"], "absent": c["absent"], "sessions": c["sessions"]})
    return out


@router.get("/section-wise")
def section_wise(course_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    studs = _students(db, user)
    pct = compute_percentages(db, studs, course_id=course_id)
    groups = defaultdict(list)
    for s in studs:
        groups[s.section_id].append(pct[s.id]["percentage"])
    labels = {s.id: s.label for s in db.query(Section).all()}
    out = []
    for sid, vals in groups.items():
        known = [v for v in vals if v is not None]
        out.append({"section_id": sid, "section": labels.get(sid, "Unassigned"), "count": len(vals),
                    "avg_percentage": round(sum(known) / len(known), 1) if known else None})
    return sorted(out, key=lambda r: r["section"])


@router.get("/distribution")
def distribution(course_id: Optional[int] = None, section_id: Optional[int] = None, db: Session = Depends(get_db),
                 user: User = Depends(require_staff)):
    studs = _students(db, user, section_id)
    pct = compute_percentages(db, studs, course_id=course_id)
    buckets = {"90-100": 0, "75-90": 0, "60-75": 0, "0-60": 0, "No sessions yet": 0}
    for v in pct.values():
        p = v["percentage"]
        key = ("No sessions yet" if p is None else "90-100" if p >= 90 else "75-90" if p >= 75
               else "60-75" if p >= 60 else "0-60")
        buckets[key] += 1
    return [{"range": k, "count": n} for k, n in buckets.items()]


@router.get("/recent-activity")
def recent_activity(limit: int = Query(10, ge=1, le=50), db: Session = Depends(get_db), user: User = Depends(require_staff)):
    from app.models.audit import AuditLog
    q = db.query(AuditLog)
    if user.role != "admin":
        q = q.filter(AuditLog.actor_id == user.id)
    return [{"action": a.action, "record_type": a.record_type, "record_id": a.record_id,
             "actor": a.actor_email, "timestamp": to_local(a.timestamp)} for a in
            q.filter(~AuditLog.action.like("auth.%")).order_by(AuditLog.timestamp.desc()).limit(limit).all()]
