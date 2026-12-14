from types import SimpleNamespace

import pytest

from app.services.attendance_eligibility import evaluate


class FakeQuery:
    def __init__(self, found):
        self.found = found

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self.found


class FakeDB:
    def __init__(self, duplicate=False):
        self.duplicate = duplicate

    def query(self, *args, **kwargs):
        return FakeQuery(object() if self.duplicate else None)


def _result(**overrides):
    base = {"status": "recognized", "face_count": 1, "quality_status": "ACCEPTED",
            "liveness_status": "LIVE", "match_score": 0.8, "identity_key": "student_1"}
    base.update(overrides)
    return base


def _evaluate(result=None, *, session=None, student=None, db=None, calibration_status=None, model_ready=True):
    session = session if session is not None else SimpleNamespace(id=1, status="active", section_id=10)
    student = student if student is not None else SimpleNamespace(id=1, enrollment_status="active", section_id=10)
    cal = calibration_status or {"valid": True, "reason_code": "CALIBRATION_VALID"}
    return evaluate(result=result or _result(), session=session, student=student, db=db or FakeDB(),
                    user=SimpleNamespace(id=1), threshold=0.42, model_ready=model_ready, calibration=cal)


def test_all_gates_pass():
    decision = _evaluate()
    assert decision["allowed"] is True
    assert decision["reason_code"] == "ELIGIBLE"


@pytest.mark.parametrize("overrides,code", [
    ({"status": "no_face", "face_count": 0}, "NO_FACE"),
    ({"face_count": 2}, "MULTIPLE_FACES"),
    ({"quality_status": "REJECTED"}, "LOW_FACE_QUALITY"),
    ({"status": "ambiguous"}, "AMBIGUOUS_MATCH"),
    ({"status": "unknown", "identity_key": None}, "UNKNOWN_FACE"),
    ({"liveness_status": "SPOOF_SUSPECTED"}, "SPOOF_SUSPECTED"),
    ({"liveness_status": "PAD_UNAVAILABLE"}, "PAD_UNAVAILABLE"),
    ({"liveness_status": "PAD_UNVALIDATED"}, "PAD_UNVALIDATED"),
    ({"liveness_status": "INCONCLUSIVE"}, "INCONCLUSIVE_LIVENESS"),
    ({"match_score": 0.1}, "LOW_MATCH_SCORE"),
    ({"status": "invalid_image"}, "INVALID_IMAGE"),
    ({"status": "model_error"}, "MODEL_ERROR"),
])
def test_failed_gates_return_reason_codes(overrides, code):
    decision = _evaluate(_result(**overrides))
    assert decision["allowed"] is False
    assert decision["reason_code"] == code
    assert code in decision["failed_gates"]


def test_model_and_calibration_gates_run_first():
    decision = _evaluate(model_ready=False)
    assert decision["reason_code"] == "MODEL_UNAVAILABLE"

    decision = _evaluate(calibration_status={"valid": False, "reason_code": "CALIBRATION_UNAVAILABLE"})
    assert decision["reason_code"] == "CALIBRATION_UNAVAILABLE"

    decision = _evaluate(calibration_status={"valid": False, "reason_code": "CALIBRATION_INVALID"})
    assert decision["reason_code"] == "CALIBRATION_INVALID"


def test_invalid_session_and_duplicate_are_rejected():
    inactive = SimpleNamespace(id=1, status="completed", section_id=10)
    assert _evaluate(session=inactive)["reason_code"] == "INVALID_SESSION"

    wrong_section = SimpleNamespace(id=1, enrollment_status="active", section_id=99)
    assert _evaluate(student=wrong_section)["reason_code"] == "INVALID_SESSION"

    assert _evaluate(db=FakeDB(duplicate=True))["reason_code"] == "DUPLICATE_ATTENDANCE"
