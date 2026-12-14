from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from app.database.database import Base
from app.models._common import utcnow


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    actor_email = Column(String, nullable=True)
    action = Column(String, nullable=False, index=True)
    record_type = Column(String, nullable=True)
    record_id = Column(String, nullable=True)
    reason = Column(Text, nullable=True)
    policy_version = Column(String, default="v1.0")
    timestamp = Column(DateTime, default=utcnow, index=True)
    details = Column(Text, nullable=True)


class AppSetting(Base):
    """Persistent, admin-managed runtime settings (e.g. recognition threshold)."""
    __tablename__ = "app_settings"
    key = Column(String, primary_key=True)
    value = Column(String, nullable=False)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime, default=utcnow)
