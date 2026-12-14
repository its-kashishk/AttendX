from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from app.database.database import Base
from app.models._common import utcnow

ROLES = ("admin", "faculty", "student")


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    role = Column(String, nullable=False, default="faculty")  # admin | faculty | student
    is_active = Column(Boolean, default=True)
    # Student-role accounts are linked to exactly one student record.
    student_id = Column(Integer, ForeignKey("students.id", ondelete="SET NULL"), nullable=True)
    # Incremented on password change / deactivation -> invalidates all older tokens.
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    password_changed_at = Column(DateTime, nullable=True)
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    __table_args__ = (UniqueConstraint("student_id", name="uq_users_student_id"),)


class RevokedToken(Base):
    """Tokens explicitly invalidated by logout (kept until their natural expiry)."""
    __tablename__ = "revoked_tokens"
    jti = Column(String, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    revoked_at = Column(DateTime, default=utcnow)
