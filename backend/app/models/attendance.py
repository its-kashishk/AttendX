from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from app.database.database import Base
from app.models._common import utcnow

ATTENDANCE_STATUSES = ("present", "absent")
ATTENDANCE_SOURCES = ("webcam", "manual", "cctv", "legacy")
OBSERVATION_OUTCOMES = ("PRESENT_OBSERVED", "NOT_OBSERVED", "INCONCLUSIVE", "CAMERA_UNAVAILABLE")
CHECKPOINT_STATUSES = ("pending", "completed", "camera_unavailable")
SUGGESTION_OUTCOMES = ("PRESENT", "REVIEW_REQUIRED", "PARTIAL_EVIDENCE")
REVIEW_STATUSES = ("PENDING_REVIEW", "APPROVED", "REJECTED", "NEEDS_MANUAL_CHECK")


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("class_sessions.id"), nullable=False, index=True)
    status = Column(String, nullable=False, default="present")
    marked_by = Column(String, default="auto")  # legacy free text: auto | manual | cctv_approved
    source = Column(String, nullable=False, default="legacy", server_default="legacy")
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    suggestion_id = Column(Integer, ForeignKey("attendance_suggestions.id"), nullable=True)
    policy_version = Column(String, nullable=True)
    model_version = Column(String, nullable=True)
    timestamp = Column(DateTime, default=utcnow)
    match_score = Column(Float, nullable=True)
    liveness_status = Column(String, nullable=True)
    __table_args__ = (UniqueConstraint("student_id", "session_id", name="uq_student_session"),)


class AttendanceSuggestion(Base):
    __tablename__ = "attendance_suggestions"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    session_id = Column(Integer, ForeignKey("class_sessions.id"), nullable=False)
    positive_checkpoints = Column(Integer, default=0)
    total_valid_checkpoints = Column(Integer, default=4)
    inconclusive_checkpoints = Column(Integer, nullable=False, default=0, server_default="0")
    camera_unavailable_checkpoints = Column(Integer, nullable=False, default=0, server_default="0")
    required_checkpoints = Column(Integer, nullable=False, default=4, server_default="4")
    suggested_outcome = Column(String, nullable=False)
    explanation = Column(String, nullable=True)
    policy_version = Column(String, nullable=True)
    review_status = Column(String, default="PENDING_REVIEW")
    review_reason = Column(Text, nullable=True)
    final_status = Column(String, nullable=True)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, nullable=True)
    __table_args__ = (UniqueConstraint("session_id", "student_id", name="uq_suggestion_session_student"),)


class Checkpoint(Base):
    __tablename__ = "checkpoints"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("class_sessions.id"), nullable=False)
    checkpoint_index = Column(Integer, nullable=False)
    scheduled_at = Column(DateTime, nullable=False)
    window_seconds = Column(Integer, default=30)
    window_start = Column(DateTime, nullable=True)
    window_end = Column(DateTime, nullable=True)
    status = Column(String, default="pending")
    status_reason = Column(Text, nullable=True)
    __table_args__ = (UniqueConstraint("session_id", "checkpoint_index", name="uq_checkpoint_sequence"),)


class CheckpointObservation(Base):
    __tablename__ = "checkpoint_observations"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("class_sessions.id"), nullable=False)
    checkpoint_id = Column(Integer, ForeignKey("checkpoints.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    outcome = Column(String, nullable=False)
    confidence = Column(Float, nullable=True)
    status_reason = Column(Text, nullable=True)
    model_version = Column(String, nullable=True)
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    observed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("session_id", "student_id", "checkpoint_id", name="uq_checkpoint_obs"),)
