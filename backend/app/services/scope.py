"""Resource-ownership rules. Every router uses these helpers; the frontend is never trusted.

Admin    : everything.
Faculty  : sessions they own; read access to sessions/students/attendance of the
           (course, section) pairs they are assigned to.
Student  : only their own student record and attendance.

Resources outside the caller's scope are reported as 404 (not 403) so their
existence is not disclosed. Role-level prohibitions are reported as 403.
"""
from fastapi import HTTPException
from sqlalchemy import and_, false, or_, true, tuple_
from sqlalchemy.orm import Session

from app.models.course import FacultyAssignment
from app.models.session import ClassSession
from app.models.student import Student


def not_found(what="Resource"):
    return HTTPException(404, f"{what} not found")


def forbidden(msg="Not enough permissions"):
    return HTTPException(403, msg)


def assignment_pairs(db: Session, user) -> set[tuple[int, int]]:
    rows = db.query(FacultyAssignment.course_id, FacultyAssignment.section_id).filter(
        FacultyAssignment.faculty_id == user.id).all()
    return {(c, s) for c, s in rows}


def faculty_section_ids(db: Session, user) -> set[int]:
    return {s for _, s in assignment_pairs(db, user)}


def session_filter(db: Session, user):
    """SQL condition limiting ClassSession rows to those the user may see."""
    if user.role == "admin":
        return true()
    if user.role == "faculty":
        pairs = assignment_pairs(db, user)
        cond = ClassSession.faculty_id == user.id
        if pairs:
            cond = or_(cond, tuple_(ClassSession.course_id, ClassSession.section_id).in_(list(pairs)))
        return cond
    if user.role == "student" and user.student_id:
        st = db.get(Student, user.student_id)
        if st and st.section_id:
            return ClassSession.section_id == st.section_id
    return false()


def visible_sessions(db: Session, user):
    return db.query(ClassSession).filter(session_filter(db, user))


def get_visible_session(db: Session, user, session_id: int) -> ClassSession:
    cs = visible_sessions(db, user).filter(ClassSession.id == session_id).first()
    if cs is None:
        raise not_found("Session")
    return cs


def get_managed_session(db: Session, user, session_id: int) -> ClassSession:
    """Owner faculty or admin. Students -> 403. Others -> 404 (or 403 if they can see it)."""
    if user.role == "student":
        raise forbidden()
    cs = get_visible_session(db, user, session_id)
    if user.role != "admin" and cs.faculty_id != user.id:
        raise forbidden("Only the faculty member who owns this session (or an administrator) may do this")
    return cs


def student_filter(db: Session, user):
    if user.role == "admin":
        return true()
    if user.role == "faculty":
        secs = faculty_section_ids(db, user)
        return Student.section_id.in_(list(secs)) if secs else false()
    if user.role == "student" and user.student_id:
        return Student.id == user.student_id
    return false()


def visible_students(db: Session, user):
    return db.query(Student).filter(student_filter(db, user))


def get_visible_student(db: Session, user, student_id: int) -> Student:
    st = visible_students(db, user).filter(Student.id == student_id).first()
    if st is None:
        raise not_found("Student")
    return st


def is_assigned(db: Session, user, course_id: int, section_id: int) -> bool:
    return db.query(FacultyAssignment).filter(and_(
        FacultyAssignment.faculty_id == user.id, FacultyAssignment.course_id == course_id,
        FacultyAssignment.section_id == section_id)).first() is not None
