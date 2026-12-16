from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.security import get_current_user, require_admin, require_staff
from app.database.database import get_db
from app.models.student import Student
from app.models.user import User
from app.services import calibration, demo_preview, settings_service, unknown_face_service
from app.services.attendance_eligibility import evaluate
from app.services.attendance_service import write_attendance
from app.services.audit_service import log_audit
from app.services.ml_runtime import model_status, require_genuine_model
from app.services.scope import get_managed_session
from ml_engine import config as ml_config

router = APIRouter(prefix="/api/recognition", tags=["recognition"])


class FrameIn(BaseModel):
    image: str = Field(min_length=100, max_length=6_000_000)
    session_id: Optional[int] = None


class ThresholdIn(BaseModel):
    threshold: float


class DemoFrameIn(BaseModel):
    image: str = Field(min_length=100, max_length=6_000_000)
    session_id: Optional[int] = None
    student_id: Optional[int] = None
    label: Optional[str] = Field(default=None, max_length=120)


def _advisory_pad(result: dict) -> dict:
    pad = dict((result.get("pad") or {}))
    real = pad.get("bona_fide_score")
    spoof = pad.get("spoof_score")
    # Advisory-only interpretation. NEVER a validated LIVE decision.
    if real is None or spoof is None:
        label = "PAD_UNAVAILABLE" if result.get("liveness_status") == "PAD_UNAVAILABLE" else "PAD_INCONCLUSIVE"
    else:
        real_f, spoof_f = float(real), float(spoof)
        # Use configured thresholds only as an advisory reference; still unvalidated.
        if spoof_f >= ml_config.PAD_REAL_THRESHOLD and real_f <= ml_config.PAD_FAKE_THRESHOLD:
            label = "LIKELY_SPOOF_ADVISORY"
        elif real_f >= ml_config.PAD_REAL_THRESHOLD and spoof_f <= ml_config.PAD_FAKE_THRESHOLD:
            label = "LIKELY_REAL_ADVISORY"
        else:
            label = "UNCERTAIN_ADVISORY"
    return {
        "status": pad.get("status") or result.get("liveness_status"),
        "advisory_label": label,
        "bona_fide_score": real,
        "spoof_score": spoof,
        "raw_output": pad.get("raw_output"),
        "output_kind": pad.get("output_kind"),
        "validated": False,
        "evaluation_accepted": bool(pad.get("evaluation_accepted")),
        "deployment_approved": bool(pad.get("deployment_approved")),
        "message": pad.get("message") or result.get("liveness_reason"),
        "thresholds_reference": {
            "real_gte": ml_config.PAD_REAL_THRESHOLD,
            "spoof_lte": ml_config.PAD_FAKE_THRESHOLD,
            "note": "Reference only. PAD is unvalidated; these thresholds do not authorize attendance.",
        },
    }


def _enrich_demo_result(result: dict, *, threshold: float, cal: dict) -> dict:
    result["threshold"] = threshold
    result["calibration"] = {k: cal.get(k) for k in
                             ("state", "valid", "reason_code", "reason", "threshold", "details")}
    # Prefer face-level inference output; retain top-level fallback for older clients.
    faces = result.get("faces") or []
    order = {
        "recognized": 0,
        "ambiguous": 1,
        "unknown": 2,
        "quality_rejected": 3,
        "spoof_suspected": 4,
        "model_error": 5,
    }
    primary = (
        min(
            faces,
            key=lambda face: (
                order.get(face.get("status"), 9),
                -float(face.get("match_score") or 0.0),
            ),
        )
        if faces else None
    )
    face_pad = (primary or {}).get("pad")
    advisory_source = ({**result, "pad": face_pad}
                       if isinstance(face_pad, dict) else result)
    result["pad_advisory"] = _advisory_pad(advisory_source)
    # Stable UI fields
    result["primary_face"] = {
        "bbox": (primary or {}).get("bbox"),
        "landmarks": (primary or {}).get("landmarks"),
        "detector_confidence": (primary or {}).get("detector_confidence"),
        "quality": (primary or {}).get("quality"),
        "quality_status": (primary or {}).get("quality_status"),
        "quality_reason": (primary or {}).get("quality_reason"),
    } if primary else None
    result["demo_notice"] = {
        "pad_validated": False,
        "auto_attendance_enabled": False,
        "writes_real_attendance": False,
        "message": ("Demo preview only. PAD scores are real model outputs but PAD is UNVALIDATED "
                    "(evaluation.accepted=false, deployment.approved=false). No real attendance is written."),
    }
    return result


def _demo_decision(result: dict, *, student: Student | None, threshold: float, cal: dict) -> dict:
    # Explicitly separate identity/PAD from attendance eligibility.
    quality_ok = result.get("quality_status") == "ACCEPTED" and result.get("status") not in {"no_face", "invalid_image", "model_error", "quality_rejected"}
    face_count = int(result.get("face_count") or 0)
    single_face = face_count == 1
    pad = result.get("pad_advisory") or {}
    pad_scores_present = pad.get("bona_fide_score") is not None and pad.get("spoof_score") is not None
    pad_advisory_pass = pad.get("advisory_label") == "LIKELY_REAL_ADVISORY"
    identity_status = result.get("status")
    identity_recognized = identity_status == "recognized" and student is not None
    match_score = float(result.get("match_score") or 0.0)

    blockers = []
    if not quality_ok:
        blockers.append("QUALITY_NOT_ACCEPTED")
    if not single_face:
        blockers.append("NO_FACE" if face_count == 0 else "MULTIPLE_FACES")
    if not pad_scores_present:
        blockers.append("PAD_SCORE_UNAVAILABLE")
    elif not pad_advisory_pass:
        blockers.append("PAD_ADVISORY_NOT_REAL")
    if identity_status == "ambiguous":
        blockers.append("IDENTITY_AMBIGUOUS")
    elif identity_status == "unknown" or not identity_recognized:
        blockers.append("IDENTITY_NOT_RECOGNIZED")
    if identity_recognized and match_score < float(threshold):
        blockers.append("LOW_MATCH_SCORE")
    # Mandatory safety gate: PAD is not validated for attendance.
    blockers.append("PAD_VALIDATION_GATE_BLOCKED")
    if not (cal or {}).get("valid"):
        blockers.append((cal or {}).get("reason_code") or "CALIBRATION_UNAVAILABLE")

    # Preview eligibility is intentionally impossible while PAD is unvalidated.
    preview_eligible = False
    return {
        "preview_eligible": preview_eligible,
        "preview_status": "blocked",
        "identity_verified": bool(identity_recognized and match_score >= float(threshold) and single_face and quality_ok),
        "pad_advisory_pass": bool(pad_advisory_pass and pad_scores_present),
        "pad_validated": False,
        "would_write_real_attendance": False,
        "blocked_reasons": blockers,
        "message": ("Preview blocked. Identity/PAD advisory may be shown, but attendance eligibility is "
                    "blocked because PAD validation/calibration gates are not satisfied. No attendance was written."),
    }


@router.get("/status")
def status(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    data = model_status()
    threshold = settings_service.get_value(db, "recognition_threshold")
    cal = calibration.status(threshold)
    if data.get("status") == "ready":
        from app.models.student import FaceTemplate
        total = db.query(FaceTemplate).count()
        compatible = (db.query(FaceTemplate)
                      .filter(FaceTemplate.model_version == data["embedding_model"],
                              FaceTemplate.embedding_dim == data["embedding_dim"]).count())
        data["templates"] = {"total": total, "compatible": compatible,
                             "incompatible": total - compatible}
    data["threshold"] = threshold
    data["calibration"] = cal
    data["automatic_attendance_enabled"] = bool(
        data.get("automatic_attendance_enabled") and cal.get("valid"))
    if not cal.get("valid"):
        data["message"] = (data.get("message", "") + " " +
                           "Automatic attendance is disabled because recognition calibration is "
                           f"{cal.get('reason_code', 'CALIBRATION_UNAVAILABLE')}.").strip()
    data["demo_preview"] = {
        "available": True,
        "writes_real_attendance": False,
        "storage": "in_memory_only",
        "pad_validated": False,
    }
    return data


@router.post("/recognize")
def recognize(payload: FrameIn, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    cs = get_managed_session(db, user, payload.session_id) if payload.session_id else None
    if cs is not None and cs.status != "active":
        raise HTTPException(409, f"Session is '{cs.status}'; recognition attendance needs an active session")
    pipeline = require_genuine_model()
    threshold = settings_service.get_value(db, "recognition_threshold")
    cal = calibration.status(threshold)
    result = pipeline.process_base64(payload.image, pipeline.load_gallery(db), threshold=threshold)
    result["attendance"] = None
    result["calibration"] = {k: cal.get(k) for k in
                             ("state", "valid", "reason_code", "reason", "threshold", "details")}
    # Unknown-face logging is scoped to a faculty-owned session so recognition is
    # never used as ambient surveillance.  Only non-biometric metadata is stored.
    if cs is not None:
        unknown_face_service.log_event(db, session_id=cs.id, camera_source="webcam", result=result)
    if cs is None:
        return result

    st = None
    if result.get("status") == "recognized" and result.get("identity_key"):
        try:
            st = db.get(Student, int(str(result["identity_key"]).split("_")[1]))
        except (TypeError, ValueError, IndexError):
            st = None

    # Automatic attendance requires every gate: genuine model, valid calibration,
    # one good-quality face, an unambiguous above-threshold identity match, a LIVE
    # verdict from a *validated* PAD model, a valid owned session and no duplicate.
    # Without those the result is advisory and a faculty member confirms manually.
    decision = evaluate(result=result, session=cs, student=st, db=db, user=user, threshold=threshold,
                        model_ready=bool(getattr(pipeline, "is_ready", True)),
                        calibration=cal)
    if not decision["allowed"]:
        result["attendance"] = {"created": False, "reason": decision["reason"],
                                "reason_code": decision["reason_code"],
                                "failed_gates": decision["failed_gates"]}
        return result
    try:
        rec = write_attendance(db, session=cs, student=st, status="present", source="webcam", actor=user,
                               match_score=result.get("match_score"), liveness_status=result.get("liveness_status"),
                               model_version=result.get("model_version"))
        log_audit(db, user, "attendance.webcam_marked", "attendance", rec.id,
                  details={"session_id": cs.id, "student_id": st.id, "score": round(float(result["match_score"]), 3)})
        db.commit()
        result["attendance"] = {"created": True, "attendance_id": rec.id, "reason_code": "ELIGIBLE"}
    except HTTPException as e:
        result["attendance"] = {"created": False, "reason": e.detail,
                                "reason_code": decision["reason_code"]}
    result["student"] = {"id": st.id, "college_id": st.college_id, "name": st.full_name}
    return result


@router.post("/demo-preview")
def demo_preview_frame(payload: DemoFrameIn, db: Session = Depends(get_db), user: User = Depends(require_staff)):
    """Run real PAD+face inference for a local demo. NEVER writes attendance DB."""
    pipeline = require_genuine_model()
    threshold = settings_service.get_value(db, "recognition_threshold")
    cal = calibration.status(threshold)
    result = pipeline.process_base64(payload.image, pipeline.load_gallery(db), threshold=threshold)
    _enrich_demo_result(result, threshold=threshold, cal=cal)

    st = None
    identity_key = result.get("identity_key")
    if result.get("status") == "recognized" and identity_key:
        try:
            st = db.get(Student, int(str(identity_key).split("_")[1]))
        except (TypeError, ValueError, IndexError):
            st = None
    if st is not None:
        result["student"] = {"id": st.id, "college_id": st.college_id, "name": st.full_name,
                             "section": st.section, "section_id": st.section_id}

    decision = _demo_decision(result, student=st, threshold=threshold, cal=cal)
    result["demo_decision"] = decision

    # Store an in-memory preview row only (no DB). Even "present_preview" is not
    # allowed while PAD is unvalidated; decision.preview_eligible is always False.
    preview_row = demo_preview.record({
        "label": payload.label or "live-demo",
        "status": result.get("status"),
        "identity_key": identity_key,
        "student": result.get("student"),
        "match_score": result.get("match_score"),
        "threshold": threshold,
        "liveness_status": result.get("liveness_status"),
        "pad_advisory": result.get("pad_advisory"),
        "quality_status": result.get("quality_status"),
        "quality_reason": result.get("quality_reason"),
        "preview_status": decision["preview_status"],
        "preview_eligible": decision["preview_eligible"],
        "blocked_reasons": decision["blocked_reasons"],
        "pad_validated": False,
        "db_written": False,
    })
    result["demo_preview"] = {"saved": True, "row": preview_row, "summary": demo_preview.summary()}
    result["attendance"] = {
        "created": False,
        "reason_code": "PAD_VALIDATION_GATE_BLOCKED",
        "reason": decision["message"],
        "failed_gates": decision["blocked_reasons"],
        "demo_only": True,
    }
    return result


@router.get("/demo-preview")
def list_demo_preview(user: User = Depends(require_staff)):
    return {"items": demo_preview.rows(), "summary": demo_preview.summary(), "pad_validated": False}


@router.post("/demo-preview/reset")
def reset_demo_preview(user: User = Depends(require_staff)):
    demo_preview.reset()
    return {"reset": True, "summary": demo_preview.summary(), "pad_validated": False}


@router.get("/threshold")
def get_threshold(db: Session = Depends(get_db), user: User = Depends(require_staff)):
    return {"threshold": settings_service.get_value(db, "recognition_threshold"), **model_status()}


@router.post("/threshold")
def set_threshold(payload: ThresholdIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        old, new = settings_service.set_value(db, "recognition_threshold", payload.threshold, admin)
    except ValueError as e:
        raise HTTPException(422, str(e))
    log_audit(db, admin, "settings.recognition_threshold_changed", "setting", "recognition_threshold",
              details={"old": old, "new": new})
    db.commit()
    return {"threshold": new}
