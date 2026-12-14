from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.database.database import Base
from app.models._common import utcnow

SESSION_STATES = ("scheduled", "active", "completed", "cancelled")
DEFAULT_CHECKPOINT_OFFSETS = "0,10,20,30"
DEFAULT_POLICY_VERSION = "cctv-prototype-2of4-v1"


class ClassSession(Base):
    __tablename__ = "class_sessions"
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    section = Column(String, nullable=False)                # display copy of Section.name
    section_id = Column(Integer, ForeignKey("sections.id"), nullable=True, index=True)
    faculty_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    start_time = Column(DateTime, nullable=False)           # planned start (UTC)
    end_time = Column(DateTime, nullable=False)             # planned end (UTC)
    started_at = Column(DateTime, nullable=True)            # actual start
    ended_at = Column(DateTime, nullable=True)              # actual end
    status = Column(String, default="scheduled", index=True)  # see SESSION_STATES
    cancel_reason = Column(Text, nullable=True)
    attendance_mode = Column(String, default="webcam")      # webcam | cctv | manual
    # CCTV checkpoint configuration (prototype policy, pending institutional approval)
    checkpoint_offsets = Column(String, nullable=False, default=DEFAULT_CHECKPOINT_OFFSETS, server_default=DEFAULT_CHECKPOINT_OFFSETS)
    checkpoint_window_seconds = Column(Integer, nullable=False, default=30, server_default="30")
    min_positive_checkpoints = Column(Integer, nullable=False, default=2, server_default="2")
    policy_version = Column(String, nullable=False, default=DEFAULT_POLICY_VERSION, server_default=DEFAULT_POLICY_VERSION)
    created_at = Column(DateTime, default=utcnow)

    course = relationship("Course")
    section_ref = relationship("Section")
