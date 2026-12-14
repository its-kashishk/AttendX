import base64
import binascii

import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.course_routes import get_or_create_section
from app.auth.security import get_current_user, require_admin, require_staff
from app.database.database import get_db
from app.models._common import utcnow
from app.models.attendance import AttendanceRecord
from app.models.course import Course
from app.models.session import ClassSession
from app.models.student import FaceTemplate, Student
from app.models.user import User
from app.schemas.student import EnrollRequest, ReasonIn, StudentCreate, StudentOut, StudentUpdate
from app.services.attendance_service import compute_percentages
from app.services.audit_service import log_audit
from app.services.ml_runtime import require_genuine_model
from app.services.scope import faculty_section_ids, forbidden, get_visible_student, visible_students

router = APIRouter(prefix="/api/students", tags=["students"])
MAX_IMAGE_BYTES = 4 * 1024 * 1024


@router.get("/", response_model=list[StudentOut])
def list_students(q: str = Query(None, max_length=100), branch: str = None, section: str = None, semester: str = None,
                  section_id: int = None, status: str = None, skip: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=1000),
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    qry = visible_students(db, user)
    if q:
        like = f"%{q.strip()}%"
        qry = qry.filter(or_(Student.full_name.ilike(like), Student.college_id.ilike(like)))
    for col, val in ((Student.branch, branch), (Student.section, section), (Student.semester, semester),
                     (Student.section_id, section_id), (Student.enrollment_status, status)):
        if val not in (None, ""):
            qry = qry.filter(col == val)
    return qry.order_by(Student.college_id).offset(skip).limit(limit).all()


@router.get("/{student_id}", response_model=StudentOut)
def get_student(student_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return get_visible_student(db, user, student_id)


@router.post("/", response_model=StudentOut, status_code=201)
def create_student(payload: StudentCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    cid = payload.college_id.strip().upper()
    if db.query(Student).filter(Student.college_id == cid).first():
        raise HTTPException(409, "A student with this college ID already exists")
    sec = get_or_create_section(db, payload.branch, payload.semester, payload.section)
    s = Student(college_id=cid, full_name=payload.full_name.strip(), branch=sec.branch, semester=sec.semester,
                section=sec.name, section_id=sec.id, email=(payload.email or None), enrollment_status="active")
    db.add(s)
    db.flush()
    log_audit(db, admin, "student.created", "student", s.id, details={"college_id": cid, "section": sec.label})
    db.commit()
    return s


@router.put("/{student_id}", response_model=StudentOut)
def update_student(student_id: int, payload: StudentUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    s = get_visible_student(db, admin, student_id)
    data = payload.model_dump(exclude_unset=True)
    before = {k: getattr(s, k) for k in data}
    for k in ("full_name", "email"):
        if k in data:
            setattr(s, k, data[k].strip() if isinstance(data[k], str) else data[k])
    if any(k in data for k in ("branch", "semester", "section")):
        sec = get_or_create_section(db, data.get("branch", s.branch), data.get("semester", s.semester),
                                    data.get("section", s.section))
        s.branch, s.semester, s.section, s.section_id = sec.branch, sec.semester, sec.name, sec.id
    log_audit(db, admin, "student.updated", "student", s.id, details={"before": before, "after": data})
    db.commit()
    return s


def _set_status(db, admin, student_id, status, action):
    s = get_visible_student(db, admin, student_id)
    s.enrollment_status = status
    log_audit(db, admin, action, "student", s.id)
    db.commit()
    return {"message": f"Student {status}", "id": s.id}


@router.post("/{student_id}/deactivate")
def deactivate(student_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return _set_status(db, admin, student_id, "inactive", "student.deactivated")


@router.post("/{student_id}/reactivate")
def reactivate(student_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return _set_status(db, admin, student_id, "active", "student.reactivated")


def _can_enroll(db, user, s: Student):
    if user.role == "admin":
        return
    if user.role == "faculty" and s.section_id in faculty_section_ids(db, user):
        return
    raise forbidden("Only administrators or faculty assigned to the student's section may enroll faces")


def _decode(b64: str):
    if "," in b64:
        b64 = b64.split(",", 1)[1]
    try:
        data = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        return None, "not valid base64"
    if len(data) > MAX_IMAGE_BYTES:
        return None, "image larger than 4 MB"
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return (img, None) if img is not None else (None, "not a decodable image")


@router.post("/{student_id}/enroll")
def enroll_faces(student_id: int, payload: EnrollRequest, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    """Enroll 3-10 images with the genuine YuNet + SFace pipeline.

    Each image is reported individually (accepted/rejected + reason). A face is
    rejected when it contains zero or several people, fails the quality gate,
    cannot be aligned, or duplicates an already-accepted view. Templates are only
    written when at least three distinct images produce a valid embedding; an
    existing gallery is replaced atomically so a failed run never leaves a
    student with a half-built template set.
    """
    s = get_visible_student(db, user, student_id)
    _can_enroll(db, user, s)
    if s.enrollment_status != "active":
        raise HTTPException(409, "Student is not active")
    pipeline = require_genuine_model()   # 503 until genuine models are installed
    accepted: list = []
    results: list[dict] = []
    for idx, b64 in enumerate(payload.images, start=1):
        img, err = _decode(b64)
        if img is None:
            results.append({"image": idx, "status": "rejected", "reason": err})
            continue
        outcome = pipeline.enroll_frame(img)
        if not outcome.get("ok"):
            results.append({"image": idx, "status": "rejected", "reason": outcome.get("error"),
                            "quality": outcome.get("quality")})
            continue
        emb = outcome["embedding"]
        duplicate = any(pipeline.embedder.cosine(emb, prev) > 0.995 for prev in accepted)
        if duplicate:
            results.append({"image": idx, "status": "rejected",
                            "reason": "near-duplicate of an already accepted image; vary the pose or lighting",
                            "quality": outcome.get("quality")})
            continue
        accepted.append(emb)
        results.append({"image": idx, "status": "accepted", "reason": None,
                        "detector_confidence": outcome.get("detector_confidence"),
                        "quality": outcome.get("quality")})
    errors = [f"image {r['image']}: {r['reason']}" for r in results if r["status"] == "rejected"]
    if len(accepted) < 3:
        raise HTTPException(422, {"message": f"Enrollment needs at least 3 distinct usable images; got {len(accepted)}.",
                                  "accepted": len(accepted), "results": results, "errors": errors})
    db.query(FaceTemplate).filter(FaceTemplate.student_id == s.id).delete()
    for emb in accepted:
        db.add(FaceTemplate(student_id=s.id, embedding=emb.astype(np.float32).tobytes(), embedding_dim=len(emb),
                            model_version=pipeline.embedder.model_version))
    s.face_enrolled, s.enrollment_at = True, utcnow()
    log_audit(db, user, "student.face_enrolled", "student", s.id,
              details={"templates": len(accepted), "model_version": pipeline.embedder.model_version,
                       "rejected": len(errors)})
    db.commit()
    return {"message": "enrolled", "templates": len(accepted), "accepted": len(accepted),
            "results": results, "errors": errors, "model_version": pipeline.embedder.model_version}


@router.delete("/{student_id}/face-templates")
def delete_face_templates(student_id: int, payload: ReasonIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Explicit biometric deletion (e.g. consent withdrawn). Attendance records are kept."""
    s = get_visible_student(db, admin, student_id)
    n = db.query(FaceTemplate).filter(FaceTemplate.student_id == s.id).delete()
    s.face_enrolled, s.enrollment_at = False, None
    log_audit(db, admin, "student.biometrics_deleted", "student", s.id, reason=payload.reason, details={"templates": n})
    db.commit()
    return {"message": "Face templates deleted", "templates_deleted": n}


@router.get("/{student_id}/enrollment-status")
def enrollment_status(student_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = get_visible_student(db, user, student_id)
    rows = db.query(FaceTemplate.model_version).filter(FaceTemplate.student_id == s.id).all()
    versions = sorted({r[0] for r in rows})
    return {"student_id": s.id, "face_enrolled": s.face_enrolled, "templates": len(rows),
            "model_versions": versions, "enrollment_at": s.enrollment_at}


@router.get("/{student_id}/attendance")
def student_attendance(student_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = get_visible_student(db, user, student_id)
    rows = (db.query(AttendanceRecord, ClassSession, Course)
            .join(ClassSession, ClassSession.id == AttendanceRecord.session_id)
            .join(Course, Course.id == ClassSession.course_id)
            .filter(AttendanceRecord.student_id == s.id).order_by(ClassSession.start_time.desc()).all())
    return {"student_id": s.id, "summary": compute_percentages(db, [s])[s.id],
            "records": [{"id": r.id, "session_id": cs.id, "course_code": c.code, "course_name": c.name,
                         "session_start": cs.start_time, "status": r.status, "source": r.source,
                         "timestamp": r.timestamp} for r, cs, c in rows]}
