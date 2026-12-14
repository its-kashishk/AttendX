"""Scoped, filtered attendance rows shared by the attendance list, reports and exports."""
from dataclasses import dataclass
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.models.attendance import AttendanceRecord
from app.models.course import Course
from app.models.session import ClassSession
from app.models.student import Student
from app.services.scope import session_filter
from app.services.timeutil import day_bounds_utc, to_local


@dataclass
class Filters:
    date_from: Optional[date] = None
    date_to: Optional[date] = None      # inclusive (local calendar day)
    course_id: Optional[int] = None
    section_id: Optional[int] = None
    session_id: Optional[int] = None
    student_id: Optional[int] = None
    status: Optional[str] = None

    def describe(self) -> str:
        parts = [f"{k}={v}" for k, v in self.__dict__.items() if v not in (None, "")]
        return ", ".join(parts) or "none"


def attendance_rows(db: Session, user, f: Filters, limit: Optional[int] = None) -> list[dict]:
    q = (db.query(AttendanceRecord, ClassSession, Course, Student)
         .join(ClassSession, ClassSession.id == AttendanceRecord.session_id)
         .join(Course, Course.id == ClassSession.course_id)
         .join(Student, Student.id == AttendanceRecord.student_id)
         .filter(session_filter(db, user)))
    if user.role == "student":
        q = q.filter(AttendanceRecord.student_id == (user.student_id or -1))
    if f.date_from:
        q = q.filter(ClassSession.start_time >= day_bounds_utc(f.date_from)[0])
    if f.date_to:
        q = q.filter(ClassSession.start_time < day_bounds_utc(f.date_to)[1])
    for col, val in ((ClassSession.course_id, f.course_id), (ClassSession.section_id, f.section_id),
                     (ClassSession.id, f.session_id), (AttendanceRecord.student_id, f.student_id),
                     (AttendanceRecord.status, f.status)):
        if val not in (None, ""):
            q = q.filter(col == val)
    q = q.order_by(ClassSession.start_time.desc(), Student.college_id)
    if limit:
        q = q.limit(limit)
    out = []
    for r, cs, c, s in q.all():
        local_start = to_local(cs.start_time)
        out.append({
            "id": r.id, "date": local_start.date().isoformat(), "session_id": cs.id,
            "session_start": local_start.strftime("%Y-%m-%d %H:%M"), "course_code": c.code, "course_name": c.name,
            "section": cs.section_ref.label if cs.section_ref else cs.section, "section_id": cs.section_id,
            "student_id": s.id, "college_id": s.college_id, "student_name": s.full_name, "status": r.status,
            "source": r.source, "marked_at": to_local(r.timestamp).strftime("%Y-%m-%d %H:%M:%S") if r.timestamp else "",
            "match_score": r.match_score, "session_status": cs.status})
    return out
