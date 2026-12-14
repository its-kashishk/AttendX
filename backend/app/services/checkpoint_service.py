"""CCTV periodic-attendance checkpoints, observations, suggestions and faculty review.

Prototype policy (configurable per session, pending institutional approval):
  * required checkpoints = number of configured offsets (default 4: 0,10,20,30 min)
  * a checkpoint is VALID for a student when it produced PRESENT_OBSERVED or NOT_OBSERVED
  * all checkpoints valid and positives >= min_positive (default 2)  -> PRESENT
  * all checkpoints valid and positives <  min_positive              -> REVIEW_REQUIRED (never auto-absent)
  * fewer valid checkpoints than required                            -> PARTIAL_EVIDENCE (review)
  * INCONCLUSIVE / CAMERA_UNAVAILABLE / missing observations are never evidence of absence.
Only an authorised faculty APPROVAL writes a final attendance record.
"""
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models._common import utcnow
from app.models.attendance import (OBSERVATION_OUTCOMES, AttendanceSuggestion, Checkpoint,
                                   CheckpointObservation)
from app.models.session import ClassSession
from app.models.student import Student
from app.services.attendance_service import write_attendance
from app.services.audit_service import log_audit

MIN_REASON = 5


def parse_offsets(text: str) -> list[int]:
    try:
        vals = [int(x.strip()) for x in (text or "").split(",") if x.strip() != ""]
    except ValueError:
        raise HTTPException(422, "checkpoint_offsets must be comma-separated whole minutes, e.g. 0,10,20,30")
    if not 1 <= len(vals) <= 8 or vals != sorted(set(vals)) or vals[0] < 0:
        raise HTTPException(422, "checkpoint_offsets must be 1-8 distinct increasing minute values >= 0")
    return vals


def session_students(db: Session, cs: ClassSession) -> list[Student]:
    if cs.section_id is None:
        return []
    return (db.query(Student).filter(Student.section_id == cs.section_id, Student.enrollment_status == "active")
            .order_by(Student.college_id).all())


def schedule_checkpoints(db: Session, cs: ClassSession, actor=None) -> list[Checkpoint]:
    existing = db.query(Checkpoint).filter(Checkpoint.session_id == cs.id).order_by(Checkpoint.checkpoint_index).all()
    if existing:
        return existing
    if cs.status not in ("scheduled", "active"):
        raise HTTPException(409, f"Checkpoints can only be scheduled for scheduled or active sessions (status '{cs.status}')")
    base = cs.started_at or cs.start_time
    out = []
    for i, off in enumerate(parse_offsets(cs.checkpoint_offsets)):
        start = base + timedelta(minutes=off)
        cp = Checkpoint(session_id=cs.id, checkpoint_index=i, scheduled_at=start,
                        window_seconds=cs.checkpoint_window_seconds, window_start=start,
                        window_end=start + timedelta(seconds=cs.checkpoint_window_seconds), status="pending")
        db.add(cp)
        out.append(cp)
    log_audit(db, actor, "cctv.checkpoints_scheduled", "session", cs.id,
              details={"offsets": cs.checkpoint_offsets, "window_seconds": cs.checkpoint_window_seconds},
              policy_version=cs.policy_version)
    db.commit()
    return out


def get_session_checkpoint(db: Session, cs: ClassSession, checkpoint_id: int) -> Checkpoint:
    cp = db.get(Checkpoint, checkpoint_id)
    if cp is None or cp.session_id != cs.id:
        raise HTTPException(404, "Checkpoint not found for this session")
    return cp


def record_observation(db: Session, cs: ClassSession, cp: Checkpoint, student_id: int, outcome: str, actor=None,
                       confidence=None, reason=None, model_version=None, commit=True) -> CheckpointObservation:
    if outcome not in OBSERVATION_OUTCOMES:
        raise HTTPException(422, f"outcome must be one of {', '.join(OBSERVATION_OUTCOMES)}")
    if cs.status in ("cancelled",):
        raise HTTPException(409, "Session is cancelled")
    if cp.session_id != cs.id:
        raise HTTPException(404, "Checkpoint not found for this session")
    if cp.status == "camera_unavailable" and outcome != "CAMERA_UNAVAILABLE":
        raise HTTPException(409, "Checkpoint is marked camera-unavailable; only CAMERA_UNAVAILABLE can be recorded")
    st = db.get(Student, student_id)
    if st is None or st.section_id != cs.section_id or st.enrollment_status != "active":
        raise HTTPException(422, "Student is not an active member of this session's section")
    if confidence is not None and not 0.0 <= float(confidence) <= 1.0:
        raise HTTPException(422, "confidence must be between 0 and 1")
    if db.query(CheckpointObservation.id).filter_by(session_id=cs.id, checkpoint_id=cp.id, student_id=st.id).first():
        raise HTTPException(409, "Duplicate checkpoint observation for this student")
    obs = CheckpointObservation(session_id=cs.id, checkpoint_id=cp.id, student_id=st.id, outcome=outcome,
                                confidence=confidence, status_reason=reason, model_version=model_version,
                                recorded_by=actor.id if actor else None, observed_at=utcnow())
    db.add(obs)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate checkpoint observation for this student")
    if commit:
        db.commit()
    return obs


def mark_checkpoint(db: Session, cs: ClassSession, cp: Checkpoint, status: str, reason: str | None, actor):
    if status not in ("completed", "camera_unavailable"):
        raise HTTPException(422, "status must be 'completed' or 'camera_unavailable'")
    if status == "camera_unavailable" and not (reason and len(reason.strip()) >= MIN_REASON):
        raise HTTPException(422, "A reason is required when marking a checkpoint camera-unavailable")
    cp.status, cp.status_reason = status, reason
    log_audit(db, actor, f"cctv.checkpoint_{status}", "checkpoint", cp.id, reason=reason,
              details={"session_id": cs.id})
    db.commit()
    return cp


def _decide(required: int, valid: int, positives: int, min_pos: int) -> tuple[str, str]:
    if valid < required:
        return ("PARTIAL_EVIDENCE",
                f"Only {valid} of {required} checkpoints gave usable evidence ({positives} positive). "
                "Partial evidence: faculty review required; missing data is not treated as absence.")
    if positives >= min_pos:
        return ("PRESENT", f"Observed at {positives} of {required} valid checkpoints (rule: at least {min_pos}). Suggest PRESENT.")
    return ("REVIEW_REQUIRED", f"Observed at {positives} of {required} valid checkpoints (rule: at least {min_pos}). "
                              "Review required; the system never marks absence automatically.")


def aggregate(db: Session, cs: ClassSession, actor=None) -> dict:
    cps = db.query(Checkpoint).filter(Checkpoint.session_id == cs.id).order_by(Checkpoint.checkpoint_index).all()
    if not cps:
        raise HTTPException(409, "No checkpoints have been scheduled for this session")
    required = len(parse_offsets(cs.checkpoint_offsets))
    obs = db.query(CheckpointObservation).filter(CheckpointObservation.session_id == cs.id).all()
    by_key = {(o.student_id, o.checkpoint_id): o.outcome for o in obs}
    created = updated = frozen = 0
    now = utcnow()
    for st in session_students(db, cs):
        pos = valid = inc = cam = 0
        for cp in cps:
            out = "CAMERA_UNAVAILABLE" if cp.status == "camera_unavailable" else by_key.get((st.id, cp.id))
            if out == "PRESENT_OBSERVED":
                pos += 1; valid += 1
            elif out == "NOT_OBSERVED":
                valid += 1
            elif out == "INCONCLUSIVE":
                inc += 1
            elif out == "CAMERA_UNAVAILABLE":
                cam += 1
        outcome, why = _decide(required, valid, pos, cs.min_positive_checkpoints)
        sug = db.query(AttendanceSuggestion).filter_by(session_id=cs.id, student_id=st.id).first()
        if sug is not None and sug.review_status != "PENDING_REVIEW":
            frozen += 1        # a reviewer has acted: decision and its evidence are never rewritten
            continue
        if sug is None:
            sug = AttendanceSuggestion(session_id=cs.id, student_id=st.id, review_status="PENDING_REVIEW", created_at=now)
            db.add(sug)
            created += 1
        else:
            updated += 1
        sug.positive_checkpoints, sug.total_valid_checkpoints = pos, valid
        sug.inconclusive_checkpoints, sug.camera_unavailable_checkpoints = inc, cam
        sug.required_checkpoints, sug.suggested_outcome, sug.explanation = required, outcome, why
        sug.policy_version, sug.updated_at = cs.policy_version, now
    log_audit(db, actor, "cctv.aggregated", "session", cs.id, policy_version=cs.policy_version,
              details={"created": created, "updated": updated, "unchanged_reviewed": frozen})
    db.commit()
    return {"created": created, "updated": updated, "unchanged_reviewed": frozen}


def review(db: Session, cs: ClassSession, sug: AttendanceSuggestion, action: str, actor,
           reason: str | None = None, final_status: str | None = None) -> AttendanceSuggestion:
    if action not in ("approve", "reject", "needs_manual_check"):
        raise HTTPException(422, "action must be approve, reject or needs_manual_check")
    if sug.review_status not in ("PENDING_REVIEW", "NEEDS_MANUAL_CHECK"):
        raise HTTPException(409, f"Suggestion already {sug.review_status}")
    if cs.status == "cancelled":
        raise HTTPException(409, "Session is cancelled")
    reason = (reason or "").strip() or None
    has_reason = reason is not None and len(reason) >= MIN_REASON
    if action in ("reject", "needs_manual_check") and not has_reason:
        raise HTTPException(422, f"A reason of at least {MIN_REASON} characters is required")
    record = None
    if action == "approve":
        default = "present" if sug.suggested_outcome == "PRESENT" else None
        final = final_status or default
        if final is None:
            raise HTTPException(422, "This suggestion is not a PRESENT suggestion: choose final_status "
                                     "('present' or 'absent') and give a reason")
        if final != default and not has_reason:
            raise HTTPException(422, "A reason is required when the final status differs from the suggestion")
        st = db.get(Student, sug.student_id)
        record = write_attendance(db, session=cs, student=st, status=final, source="cctv", actor=actor,
                                  approved_by=actor.id, suggestion_id=sug.id, policy_version=sug.policy_version)
        sug.final_status = final
    sug.review_status = {"approve": "APPROVED", "reject": "REJECTED", "needs_manual_check": "NEEDS_MANUAL_CHECK"}[action]
    sug.review_reason, sug.reviewed_by, sug.reviewed_at = reason, actor.id, utcnow()
    log_audit(db, actor, f"cctv.suggestion_{action}", "suggestion", sug.id, reason=reason,
              policy_version=sug.policy_version,
              details={"session_id": cs.id, "student_id": sug.student_id, "suggested": sug.suggested_outcome,
                       "evidence": f"{sug.positive_checkpoints}/{sug.required_checkpoints}",
                       "final_status": sug.final_status, "attendance_id": record.id if record else None})
    db.commit()
    return sug
