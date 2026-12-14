from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text

from app.database.database import Base
from app.models._common import utcnow


class UnknownFaceEvent(Base):
    """Non-biometric record of a face that did not match an enrolled student.

    Privacy rules:
    * no embedding, crop or full frame is stored;
    * no candidate student IDs are stored (only similarity numbers);
    * records expire after ``UNKNOWN_FACE_RETENTION_DAYS`` and can be purged;
    * identical detections are collapsed by a cooldown to avoid mass logging.
    """

    __tablename__ = "unknown_face_events"
    id = Column(Integer, primary_key=True, index=True)
    detected_at = Column(DateTime, default=utcnow, index=True)
    session_id = Column(Integer, ForeignKey("class_sessions.id"), nullable=True, index=True)
    camera_source = Column(String, nullable=True)
    status = Column(String, nullable=False)                 # unknown | ambiguous
    best_score = Column(Float, nullable=True)
    runner_up_score = Column(Float, nullable=True)
    threshold = Column(Float, nullable=True)
    quality_status = Column(String, nullable=True)
    liveness_status = Column(String, nullable=True)
    model_version = Column(String, nullable=True)
    details = Column(Text, nullable=True)                    # non-identifying diagnostics (JSON)
    acknowledged_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
