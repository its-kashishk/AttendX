"""CCTV periodic attendance (separate from webcam attendance).

Video processing uses the shared face pipeline and therefore requires a genuine
recognition model (HTTP 503 until Phase 3). The synthetic 'simulate' endpoint
of earlier versions has been removed.
"""
import os
import uuid
from typing import Optional

import cv2
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.security import require_staff
from app.core.config import get_settings
from app.database.database import get_db
from app.models.attendance import AttendanceSuggestion, Checkpoint, CheckpointObservation
from app.models.session import ClassSession
from app.models.student import Student
from app.models.user import User
from app.services import checkpoint_service as svc
from app.services import unknown_face_service
from app.services.audit_service import log_audit
from app.services.ml_runtime import require_genuine_model
from app.services.scope import get_managed_session, get_visible_session, session_filter

router = APIRouter(prefix="/api/cctv", tags=["cctv"])
ALLOWED_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
# Extension alone is not trusted: sniff the container magic before decoding.
CONTAINER_BY_EXT = {".mp4": "mp4", ".mov": "mp4", ".avi": "avi", ".mkv": "mkv", ".webm": "mkv"}


def _container(head: bytes) -> str | None:
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return "mp4"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return "avi"
    if len(head) >= 4 and head[:4] == b"\x1a\x45\xdf\xa3":
        return "mkv"
    return None


class ObservationIn(BaseModel):
    student_id: int
    outcome: str
    confidence: Optional[float] = None
    reason: Optional[str] = Field(default=None, max_length=500)


class CheckpointStatusIn(BaseModel):
    status: str
    reason: Optional[str] = Field(default=None, max_length=500)


class ReviewIn(BaseModel):
    action: str
    reason: Optional[str] = Field(default=None, max_length=500)
    final_status: Optional[str] = Field(default=None, pattern="^(present|absent)$")


def cp_out(cp: Checkpoint) -> dict:
    return {"id": cp.id, "session_id": cp.session_id, "checkpoint_index": cp.checkpoint_index,
            "scheduled_at": cp.scheduled_at, "window_start": cp.window_start, "window_end": cp.window_end,
            "window_seconds": cp.window_seconds, "status": cp.status, "status_reason": cp.status_reason}


def sug_out(s: AttendanceSuggestion, st: Student | None, reviewer: User | None = None) -> dict:
    return {"id": s.id, "session_id": s.session_id, "student_id": s.student_id,
            "college_id": st.college_id if st else None, "student_name": st.full_name if st else None,
            "positive_checkpoints": s.positive_checkpoints, "total_valid_checkpoints": s.total_valid_checkpoints,
            "inconclusive_checkpoints": s.inconclusive_checkpoints,
            "camera_unavailable_checkpoints": s.camera_unavailable_checkpoints,
            "required_checkpoints": s.required_checkpoints, "suggested_outcome": s.suggested_outcome,
            "explanation": s.explanation, "policy_version": s.policy_version, "review_status": s.review_status,
            "review_reason": s.review_reason, "final_status": s.final_status, "reviewed_by": s.reviewed_by,
            "reviewer_name": reviewer.full_name if reviewer else None, "reviewed_at": s.reviewed_at,
            "created_at": s.created_at, "updated_at": s.updated_at}


def _sug_list(db, rows):
    studs = {s.id: s for s in db.query(Student).filter(Student.id.in_([r.student_id for r in rows] or [-1]))}
    users = {u.id: u for u in db.query(User).filter(User.id.in_([r.reviewed_by for r in rows if r.reviewed_by] or [-1]))}
    return [sug_out(r, studs.get(r.student_id), users.get(r.reviewed_by)) for r in rows]


@router.post("/sessions/{session_id}/checkpoints/schedule")
def schedule(session_id: int, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = get_managed_session(db, user, session_id)
    return [cp_out(c) for c in svc.schedule_checkpoints(db, cs, user)]


@router.get("/sessions/{session_id}/checkpoints")
def list_checkpoints(session_id: int, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = get_visible_session(db, user, session_id)
    return [cp_out(c) for c in db.query(Checkpoint).filter(Checkpoint.session_id == cs.id)
            .order_by(Checkpoint.checkpoint_index).all()]


@router.post("/sessions/{session_id}/checkpoints/{checkpoint_id}/status")
def checkpoint_status(session_id: int, checkpoint_id: int, payload: CheckpointStatusIn,
                      db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = get_managed_session(db, user, session_id)
    cp = svc.get_session_checkpoint(db, cs, checkpoint_id)
    return cp_out(svc.mark_checkpoint(db, cs, cp, payload.status, payload.reason, user))


@router.post("/sessions/{session_id}/checkpoints/{checkpoint_id}/observe", status_code=201)
def observe(session_id: int, checkpoint_id: int, payload: ObservationIn,
            db: Session = Depends(get_db), user: User = Depends(require_staff)):
    """Records one observation (manual entry / external processor). Duplicates are rejected."""
    cs = get_managed_session(db, user, session_id)
    cp = svc.get_session_checkpoint(db, cs, checkpoint_id)
    o = svc.record_observation(db, cs, cp, payload.student_id, payload.outcome, user, payload.confidence,
                               payload.reason, model_version="manual-entry", commit=False)
    log_audit(db, user, "cctv.observation_recorded", "checkpoint_observation", None, reason=payload.reason,
              details={"session_id": cs.id, "checkpoint_id": cp.id, "student_id": payload.student_id, "outcome": payload.outcome})
    db.commit()
    return {"id": o.id, "outcome": o.outcome, "student_id": o.student_id, "checkpoint_id": o.checkpoint_id}


@router.get("/sessions/{session_id}/observations")
def observations(session_id: int, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = get_visible_session(db, user, session_id)
    rows = db.query(CheckpointObservation).filter(CheckpointObservation.session_id == cs.id).all()
    return [{"id": o.id, "checkpoint_id": o.checkpoint_id, "student_id": o.student_id, "outcome": o.outcome,
             "confidence": o.confidence, "status_reason": o.status_reason, "model_version": o.model_version,
             "observed_at": o.observed_at} for o in rows]


@router.post("/sessions/{session_id}/aggregate")
def aggregate(session_id: int, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = get_managed_session(db, user, session_id)
    summary = svc.aggregate(db, cs, user)
    rows = db.query(AttendanceSuggestion).filter(AttendanceSuggestion.session_id == cs.id).all()
    return {"summary": summary, "suggestions": _sug_list(db, rows)}


@router.get("/sessions/{session_id}/suggestions")
def list_suggestions(session_id: int, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = get_visible_session(db, user, session_id)
    return _sug_list(db, db.query(AttendanceSuggestion).filter(AttendanceSuggestion.session_id == cs.id).all())


@router.get("/suggestions/pending")
def pending(db: Session = Depends(get_db), user: User = Depends(require_staff)):
    rows = (db.query(AttendanceSuggestion).join(ClassSession, ClassSession.id == AttendanceSuggestion.session_id)
            .filter(session_filter(db, user), AttendanceSuggestion.review_status.in_(["PENDING_REVIEW", "NEEDS_MANUAL_CHECK"]))
            .order_by(AttendanceSuggestion.session_id, AttendanceSuggestion.student_id).all())
    return _sug_list(db, rows)


@router.get("/suggestions/history")
def history(limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db), user: User = Depends(require_staff)):
    rows = (db.query(AttendanceSuggestion).join(ClassSession, ClassSession.id == AttendanceSuggestion.session_id)
            .filter(session_filter(db, user), AttendanceSuggestion.reviewed_at.isnot(None))
            .order_by(AttendanceSuggestion.reviewed_at.desc()).limit(limit).all())
    return _sug_list(db, rows)


@router.post("/suggestions/{suggestion_id}/review")
def review(suggestion_id: int, payload: ReviewIn, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    sug = db.get(AttendanceSuggestion, suggestion_id)
    if sug is None:
        raise HTTPException(404, "Suggestion not found")
    cs = get_managed_session(db, user, sug.session_id)   # only the owner faculty or an admin
    sug = svc.review(db, cs, sug, payload.action, user, payload.reason, payload.final_status)
    return sug_out(sug, db.get(Student, sug.student_id), user)


@router.post("/sessions/{session_id}/upload-video")
async def upload_video(session_id: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                       user: User = Depends(require_staff)):
    """Replay/demo mode: video time 0 = lecture start; checkpoint offsets are applied to video time.
    The uploaded file is stored under a random name and deleted after processing."""
    cs = get_managed_session(db, user, session_id)
    pipeline = require_genuine_model()
    settings = get_settings()
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(400, f"Unsupported file type. Allowed: {', '.join(sorted(ALLOWED_EXTS))}")
    os.makedirs(settings.TEMP_UPLOAD_DIR, exist_ok=True)
    path = os.path.join(settings.TEMP_UPLOAD_DIR, f"{uuid.uuid4().hex}{ext}")
    limit = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    size = 0
    try:
        head = await file.read(32)
        if not head:
            raise HTTPException(400, "Empty file")
        detected = _container(head)
        if detected is None or detected != CONTAINER_BY_EXT[ext]:
            raise HTTPException(400, "File content does not match an allowed video container")
        with open(path, "wb") as out:
            out.write(head)
            size = len(head)
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"File larger than {settings.MAX_UPLOAD_SIZE_MB} MB")
                out.write(chunk)
        cps = svc.schedule_checkpoints(db, cs, user)
        return _process_video(db, cs, cps, path, pipeline, user)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _process_video(db, cs, cps, path, pipeline, user):
    from app.services import settings_service
    threshold = settings_service.get_value(db, "recognition_threshold")
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise HTTPException(400, "Cannot decode video")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if fps <= 0 or frames <= 0:
        cap.release()
        raise HTTPException(400, "Video has no decodable frames")
    duration = frames / fps
    gallery = pipeline.load_gallery(db)
    students = {s.id for s in svc.session_students(db, cs)}
    offsets = svc.parse_offsets(cs.checkpoint_offsets)
    report = []
    for cp, off in zip(cps, offsets):
        if cp.status != "pending":
            report.append({"checkpoint": cp.checkpoint_index, "skipped": f"status {cp.status}"})
            continue
        start = off * 60
        seen, uncertain, decoded = {}, 0, 0
        for k in range(10):                                   # 10 samples spread over the window
            t = start + k * cs.checkpoint_window_seconds / 10
            if t >= duration:
                break
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            decoded += 1
            analysed = pipeline.process_frame_all(frame, gallery, threshold=threshold)
            for face in analysed["faces"]:
                if face["status"] == "recognized" and face.get("liveness_status") == "LIVE":
                    sid = int(face["identity_key"].split("_")[1])
                    if sid in students:
                        seen[sid] = max(seen.get(sid, 0.0), float(face.get("match_score") or 0.0))
                else:
                    # Unknown/ambiguous/quality-rejected faces, and anything that
                    # has not passed a validated PAD check, count as inconclusive.
                    uncertain += 1
                    unknown_face_service.log_event(db, session_id=cs.id, camera_source="cctv:video",
                                                   result=face, commit=False)
        if decoded == 0:
            svc.mark_checkpoint(db, cs, cp, "camera_unavailable", "No decodable footage for this checkpoint window", user)
            report.append({"checkpoint": cp.checkpoint_index, "outcome": "CAMERA_UNAVAILABLE"})
            continue
        for sid in students:
            if sid in seen:
                outcome, reason = "PRESENT_OBSERVED", None
            elif uncertain:
                outcome, reason = "INCONCLUSIVE", f"{uncertain} face(s) could not be verified in this window"
            else:
                outcome, reason = "NOT_OBSERVED", "No match in a usable window"
            try:
                svc.record_observation(db, cs, cp, sid, outcome, user, seen.get(sid), reason,
                                       pipeline.embedder.model_version, commit=False)
            except HTTPException as e:
                if e.status_code != 409:
                    raise
        cp.status = "completed"
        db.commit()
        report.append({"checkpoint": cp.checkpoint_index, "frames": decoded, "recognized": len(seen), "unverified_faces": uncertain})
    cap.release()
    log_audit(db, user, "cctv.video_processed", "session", cs.id, details={"duration_s": round(duration, 1)}, commit=True)
    summary = svc.aggregate(db, cs, user)
    return {"mode": "recorded-video replay", "duration_seconds": round(duration, 1), "checkpoints": report, "summary": summary}
