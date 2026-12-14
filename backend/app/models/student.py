from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.orm import relationship
from app.database.database import Base
from app.models._common import utcnow


class Student(Base):
    __tablename__ = "students"
    id = Column(Integer, primary_key=True, index=True)
    college_id = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=False)
    branch = Column(String, nullable=False)
    semester = Column(String, nullable=False)
    section = Column(String, nullable=False)          # display copy of Section.name
    section_id = Column(Integer, ForeignKey("sections.id"), nullable=True, index=True)
    email = Column(String, nullable=True)
    enrollment_status = Column(String, default="active")  # active | inactive | graduated
    face_enrolled = Column(Boolean, default=False)
    enrollment_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    section_ref = relationship("Section")


class FaceTemplate(Base):
    __tablename__ = "face_templates"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    embedding = Column(LargeBinary, nullable=False)  # float32 bytes — never returned by any API
    embedding_dim = Column(Integer, nullable=False, default=128)
    quality_score = Column(Float, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    model_version = Column(String, default="baseline-1")
    student = relationship("Student", backref="face_templates")
