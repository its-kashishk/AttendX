"""One central decision for automatic webcam attendance.

Every gate is evaluated here so recognition, API responses and tests cannot
disagree about why attendance was or was not written.  The function is pure with
respect to the database except for the duplicate-attendance lookup; it never
writes anything.

Manual attendance and faculty-approved CCTV review do not use this gate: they
must keep working when PAD or calibration is unavailable.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.attendance import AttendanceRecord
from app.models.student import Student
from app.models.user import User

# Highest-priority reason first.  A caller gets the first failed gate as the
# primary code plus the full list.
REASON_PRIORITY = (
    "MODEL_UNAVAILABLE",
    "INVALID_IMAGE",
    "MODEL_ERROR",
    "CALIBRATION_UNAVAILABLE",
    "CALIBRATION_INVALID",
    "NO_FACE",
    "MULTIPLE_FACES",
    "LOW_FACE_QUALITY",
    "AMBIGUOUS_MATCH",
    "UNKNOWN_FACE",
    "SPOOF_SUSPECTED",
    "PAD_UNAVAILABLE",
    "PAD_UNVALIDATED",
    "INCONCLUSIVE_LIVENESS",
    "LOW_MATCH_SCORE",
    "INVALID_SESSION",
    "DUPLICATE_ATTENDANCE",
)

MESSAGES = {
    "MODEL_UNAVAILABLE": "Recognition models are not loaded.",
    "INVALID_IMAGE": "The submitted frame could not be decoded.",
    "MODEL_ERROR": "Face embedding failed during recognition.",
    "CALIBRATION_UNAVAILABLE": "No recognition calibration artifact is installed.",
    "CALIBRATION_INVALID": "The recognition calibration artifact failed integrity checks.",
    "NO_FACE": "No face was detected.",
    "MULTIPLE_FACES": "More than one face is visible; exactly one is required.",
    "LOW_FACE_QUALITY": "Face quality did not meet the enrollment/recognition gates.",
    "AMBIGUOUS_MATCH": "Two enrolled identities are too close to call; manual verification required.",
    "UNKNOWN_FACE": "The face does not match an enrolled student.",
    "SPOOF_SUSPECTED": "The presentation is suspected to be an attack.",
    "PAD_UNAVAILABLE": "No usable PAD model is available.",
    "PAD_UNVALIDATED": "The PAD model is not validated for attendance decisions.",
    "INCONCLUSIVE_LIVENESS": "Liveness could not be established.",
    "LOW_MATCH_SCORE": "The identity match is below the approved threshold.",
    "INVALID_SESSION": "The session or student is not valid for automatic attendance.",
    "DUPLICATE_ATTENDANCE": "Attendance is already recorded for this student and session.",
}


def _decision(failed: list[str], checks: dict) -> dict:
    for code in REASON_PRIORITY:
        if code in failed:
            return {"allowed": False, "reason_code": code, "reason": MESSAGES[code],
                    "failed_gates": failed, "checks": checks}
    return {"allowed": True, "reason_code": "ELIGIBLE", "reason": "All attendance gates passed.",
            "failed_gates": [], "checks": checks}


def evaluate(*, result: dict, session, student: Student | None, db: Session, user: User,
             threshold: float, model_ready: bool, calibration: dict) -> dict:
    """Return ``{allowed, reason_code, reason, failed_gates, checks}``.

    ``result`` is the pipeline's recognition payload.  ``session`` may be None
    (advisory recognition only).  The caller must still call ``write_attendance``
    inside a transaction; the unique constraint is the final duplicate guard.
    """
    failed: list[str] = []
    checks: dict[str, bool] = {}

    def check(code: str, ok: bool) -> None:
        checks[code] = bool(ok)
        if not ok:
            failed.append(code)

    check("MODEL_UNAVAILABLE", model_ready)
    check("INVALID_IMAGE", result.get("status") != "invalid_image")
    check("MODEL_ERROR", result.get("status") != "model_error")
    calibration_code = (calibration or {}).get("reason_code")
    check("CALIBRATION_UNAVAILABLE", calibration_code not in {"CALIBRATION_UNAVAILABLE", None})
    check("CALIBRATION_INVALID", calibration_code != "CALIBRATION_INVALID")

    face_count = int(result.get("face_count") or 0)
    check("NO_FACE", face_count > 0)
    check("MULTIPLE_FACES", face_count <= 1)
    check("LOW_FACE_QUALITY", result.get("quality_status") == "ACCEPTED")

    status = result.get("status")
    check("AMBIGUOUS_MATCH", status != "ambiguous")
    check("UNKNOWN_FACE", status != "unknown")
    check("SPOOF_SUSPECTED", result.get("liveness_status") != "SPOOF_SUSPECTED")
    check("PAD_UNAVAILABLE", result.get("liveness_status") != "PAD_UNAVAILABLE")
    check("PAD_UNVALIDATED", result.get("liveness_status") != "PAD_UNVALIDATED")
    check("INCONCLUSIVE_LIVENESS", result.get("liveness_status") == "LIVE")

    try:
        score = float(result.get("match_score") or 0.0)
    except (TypeError, ValueError):
        score = 0.0
    check("LOW_MATCH_SCORE", status == "recognized" and score >= float(threshold))

    session_ok = (session is not None and getattr(session, "status", None) == "active"
                  and student is not None and student.enrollment_status == "active"
                  and session.section_id is not None and student.section_id == session.section_id)
    check("INVALID_SESSION", session_ok)

    duplicate = False
    if session is not None and student is not None:
        duplicate = db.query(AttendanceRecord.id).filter(
            AttendanceRecord.student_id == student.id,
            AttendanceRecord.session_id == session.id,
        ).first() is not None
    check("DUPLICATE_ATTENDANCE", not duplicate)

    return _decision(failed, checks)
