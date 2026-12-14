from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.security import get_current_user, require_staff
from app.database.database import get_db
from app.models.attendance import AttendanceRecord
from app.models.course import Section
from app.models.student import Student
from app.models.user import User
from app.services import settings_service
from app.services.attendance_service import compute_percentages, write_attendance
from app.services.audit_service import log_audit
from app.services.report_service import Filters, attendance_rows
from app.services.scope import forbidden, get_managed_session, get_visible_student, visible_students
from app.services.timeutil import local_today, month_bounds_utc

router = APIRouter(prefix="/api/attendance", tags=["attendance"])


class ManualMark(BaseModel):
    student_id: int
    session_id: int
    status: str = Field(pattern="^(present|absent)$")
    reason: str = Field(min_length=5, max_length=500)


class Correction(BaseModel):
    attendance_id: int
    new_status: str = Field(pattern="^(present|absent)$")
    reason: str = Field(min_length=5, max_length=500)


@router.get("/")
def list_attendance(session_id: Optional[int] = None, student_id: Optional[int] = None, course_id: Optional[int] = None,
                    section_id: Optional[int] = None, date_from: Optional[date] = None, date_to: Optional[date] = None,
                    status: Optional[str] = None, limit: int = Query(500, ge=1, le=5000),
                    db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    f = Filters(date_from, date_to, course_id, section_id, session_id, student_id, status)
    return attendance_rows(db, user, f, limit=limit)


@router.post("/manual", status_code=201)
def manual_mark(payload: ManualMark, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = get_managed_session(db, user, payload.session_id)
    st = db.get(Student, payload.student_id)
    if st is None:
        raise HTTPException(404, "Student not found")
    rec = write_attendance(db, session=cs, student=st, status=payload.status, source="manual", actor=user)
    log_audit(db, user, "attendance.manual_marked", "attendance", rec.id, reason=payload.reason,
              details={"session_id": cs.id, "student_id": st.id, "status": payload.status})
    db.commit()
    return {"id": rec.id, "status": rec.status, "source": rec.source}


@router.post("/correct")
def correct(payload: Correction, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    rec = db.get(AttendanceRecord, payload.attendance_id)
    if rec is None:
        raise HTTPException(404, "Attendance record not found")
    cs = get_managed_session(db, user, rec.session_id)
    if cs.status == "cancelled":
        raise HTTPException(409, "Records of a cancelled session cannot be corrected")
    if rec.status == payload.new_status:
        raise HTTPException(409, f"Record is already '{rec.status}'")
    old = rec.status
    rec.status = payload.new_status
    log_audit(db, user, "attendance.corrected", "attendance", rec.id, reason=payload.reason,
              details={"old": old, "new": payload.new_status, "session_id": cs.id, "student_id": rec.student_id})
    db.commit()
    return {"id": rec.id, "old_status": old, "new_status": rec.status}


@router.get("/percentage/{student_id}")
def student_percentage(student_id: int, course_id: Optional[int] = None, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    st = get_visible_student(db, user, student_id)
    return {"student_id": st.id, **compute_percentages(db, [st], course_id=course_id)[st.id]}


def _percentage_list(db, user, course_id=None, section_id=None):
    studs = visible_students(db, user).filter(Student.enrollment_status == "active")
    if section_id:
        studs = studs.filter(Student.section_id == section_id)
    studs = studs.order_by(Student.college_id).all()
    pct = compute_percentages(db, studs, course_id=course_id)
    secs = {s.id: s.label for s in db.query(Section).all()}
    return [{"student_id": s.id, "college_id": s.college_id, "name": s.full_name, "section": secs.get(s.section_id, s.section),
             "section_id": s.section_id, **pct[s.id]} for s in studs]


@router.get("/percentages")
def percentages(course_id: Optional[int] = None, section_id: Optional[int] = None, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    if user.role == "student":
        raise forbidden()
    return _percentage_list(db, user, course_id, section_id)


@router.get("/low-attendance")
def low_attendance(threshold: Optional[float] = Query(None, ge=1, le=100), course_id: Optional[int] = None,
                   section_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    t = threshold if threshold is not None else settings_service.get_value(db, "low_attendance_threshold")
    rows = [r for r in _percentage_list(db, user, course_id, section_id)
            if r["percentage"] is not None and r["percentage"] < t]
    return {"threshold": t, "students": sorted(rows, key=lambda r: r["percentage"])}


@router.get("/daily")
def daily(day: Optional[date] = Query(None, alias="date"), course_id: Optional[int] = None, section_id: Optional[int] = None,
          db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    d = day or local_today()
    rows = attendance_rows(db, user, Filters(d, d, course_id, section_id))
    return {"date": d.isoformat(), "total": len(rows), "present": sum(r["status"] == "present" for r in rows),
            "absent": sum(r["status"] == "absent" for r in rows), "records": rows}


@router.get("/monthly")
def monthly(year: int = Query(..., ge=2000, le=2100), month: int = Query(..., ge=1, le=12), course_id: Optional[int] = None,
            section_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    start, end = month_bounds_utc(year, month)
    studs = visible_students(db, user).filter(Student.enrollment_status == "active")
    if section_id:
        studs = studs.filter(Student.section_id == section_id)
    studs = studs.order_by(Student.college_id).all()
    pct = compute_percentages(db, studs, course_id=course_id, date_from=start, date_to=end)
    return {"year": year, "month": month,
            "students": [{"student_id": s.id, "college_id": s.college_id, "name": s.full_name, **pct[s.id]} for s in studs]}
