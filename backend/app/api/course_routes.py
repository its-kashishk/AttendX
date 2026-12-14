"""Courses, sections and faculty assignments. Writes: admin only."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.security import get_current_user, require_admin
from app.database.database import get_db
from app.models.course import Course, FacultyAssignment, Section
from app.models.session import ClassSession
from app.models.student import Student
from app.models.user import User
from app.services.audit_service import log_audit
from app.services.scope import assignment_pairs, forbidden

router = APIRouter(tags=["courses"])


class CourseIn(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=150)
    branch: Optional[str] = Field(default=None, max_length=50)
    semester: Optional[str] = Field(default=None, max_length=10)


class CourseUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    branch: Optional[str] = Field(default=None, max_length=50)
    semester: Optional[str] = Field(default=None, max_length=10)


class SectionIn(BaseModel):
    branch: str = Field(min_length=1, max_length=50)
    semester: str = Field(min_length=1, max_length=10)
    name: str = Field(min_length=1, max_length=20)


class AssignmentIn(BaseModel):
    faculty_id: int
    course_id: int
    section_id: int


def course_out(c: Course) -> dict:
    return {"id": c.id, "code": c.code, "name": c.name, "branch": c.branch, "semester": c.semester, "created_at": c.created_at}


def section_out(s: Section) -> dict:
    return {"id": s.id, "name": s.name, "branch": s.branch, "semester": s.semester, "label": s.label}


def get_or_create_section(db: Session, branch: str, semester: str, name: str) -> Section:
    branch, semester, name = branch.strip(), semester.strip(), name.strip()
    sec = db.query(Section).filter_by(branch=branch, semester=semester, name=name).first()
    if sec is None:
        sec = Section(branch=branch, semester=semester, name=name)
        db.add(sec)
        db.flush()
    return sec


# ------------------------------------------------------------------ courses
@router.get("/api/courses/")
def list_courses(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(Course)
    if user.role == "faculty":
        ids = {c for c, _ in assignment_pairs(db, user)}
        q = q.filter(Course.id.in_(ids or {-1}))
    elif user.role == "student":
        st = db.get(Student, user.student_id) if user.student_id else None
        ids = [r[0] for r in db.query(FacultyAssignment.course_id).filter(
            FacultyAssignment.section_id == (st.section_id if st else -1)).distinct()]
        q = q.filter(Course.id.in_(ids or [-1]))
    return [course_out(c) for c in q.order_by(Course.code).all()]


@router.post("/api/courses/", status_code=201)
def create_course(payload: CourseIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    code = payload.code.strip().upper()
    if db.query(Course).filter(Course.code == code).first():
        raise HTTPException(409, "Course code already exists")
    c = Course(code=code, name=payload.name.strip(), branch=payload.branch, semester=payload.semester)
    db.add(c)
    db.flush()
    log_audit(db, admin, "course.created", "course", c.id, details={"code": code})
    db.commit()
    return course_out(c)


@router.patch("/api/courses/{course_id}")
def update_course(course_id: int, payload: CourseUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    c = db.get(Course, course_id)
    if c is None:
        raise HTTPException(404, "Course not found")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(c, k, v)
    log_audit(db, admin, "course.updated", "course", c.id, details=data)
    db.commit()
    return course_out(c)


@router.delete("/api/courses/{course_id}")
def delete_course(course_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    c = db.get(Course, course_id)
    if c is None:
        raise HTTPException(404, "Course not found")
    if db.query(ClassSession.id).filter(ClassSession.course_id == course_id).first():
        raise HTTPException(409, "Course has sessions and cannot be deleted")
    db.query(FacultyAssignment).filter(FacultyAssignment.course_id == course_id).delete()
    log_audit(db, admin, "course.deleted", "course", c.id, details={"code": c.code})
    db.delete(c)
    db.commit()
    return {"message": "Course deleted"}


# ------------------------------------------------------------------ sections
@router.get("/api/sections/")
def list_sections(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(Section)
    if user.role == "faculty":
        q = q.filter(Section.id.in_({s for _, s in assignment_pairs(db, user)} or {-1}))
    elif user.role == "student":
        st = db.get(Student, user.student_id) if user.student_id else None
        q = q.filter(Section.id == (st.section_id if st else -1))
    return [section_out(s) for s in q.order_by(Section.branch, Section.semester, Section.name).all()]


@router.post("/api/sections/", status_code=201)
def create_section(payload: SectionIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if db.query(Section).filter_by(branch=payload.branch.strip(), semester=payload.semester.strip(),
                                   name=payload.name.strip()).first():
        raise HTTPException(409, "Section already exists")
    s = get_or_create_section(db, payload.branch, payload.semester, payload.name)
    log_audit(db, admin, "section.created", "section", s.id, details={"label": s.label})
    db.commit()
    return section_out(s)


# ------------------------------------------------------------------ assignments
def assignment_out(a: FacultyAssignment, db: Session) -> dict:
    f = db.get(User, a.faculty_id)
    return {"id": a.id, "faculty_id": a.faculty_id, "faculty_name": f.full_name if f else None,
            "course_id": a.course_id, "course_code": a.course.code if a.course else None,
            "course_name": a.course.name if a.course else None,
            "section_id": a.section_id, "section_label": a.section.label if a.section else None}


@router.get("/api/assignments/")
def list_assignments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(FacultyAssignment)
    if user.role == "faculty":
        q = q.filter(FacultyAssignment.faculty_id == user.id)
    elif user.role != "admin":
        raise forbidden()
    return [assignment_out(a, db) for a in q.all()]


@router.post("/api/assignments/", status_code=201)
def create_assignment(payload: AssignmentIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    f = db.get(User, payload.faculty_id)
    if f is None or f.role != "faculty":
        raise HTTPException(422, "faculty_id must refer to a faculty account")
    if db.get(Course, payload.course_id) is None:
        raise HTTPException(422, "Course does not exist")
    if db.get(Section, payload.section_id) is None:
        raise HTTPException(422, "Section does not exist")
    if db.query(FacultyAssignment).filter_by(**payload.model_dump()).first():
        raise HTTPException(409, "Assignment already exists")
    a = FacultyAssignment(**payload.model_dump(), created_by=admin.id)
    db.add(a)
    db.flush()
    log_audit(db, admin, "assignment.created", "faculty_assignment", a.id, details=payload.model_dump())
    db.commit()
    return assignment_out(a, db)


@router.delete("/api/assignments/{assignment_id}")
def delete_assignment(assignment_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    a = db.get(FacultyAssignment, assignment_id)
    if a is None:
        raise HTTPException(404, "Assignment not found")
    log_audit(db, admin, "assignment.deleted", "faculty_assignment", a.id,
              details={"faculty_id": a.faculty_id, "course_id": a.course_id, "section_id": a.section_id})
    db.delete(a)
    db.commit()
    return {"message": "Assignment removed. Existing sessions keep their owner."}
