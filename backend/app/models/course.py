from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship
from app.database.database import Base
from app.models._common import utcnow


class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    branch = Column(String, nullable=True)
    semester = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class Section(Base):
    """A class group, e.g. CSE / semester 5 / section A. Students belong to one section."""
    __tablename__ = "sections"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    branch = Column(String, nullable=False, default="", server_default="")
    semester = Column(String, nullable=False, default="", server_default="")
    # Legacy column from the original schema; unused since Phase 2 (kept to preserve data).
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=True)
    created_at = Column(DateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("branch", "semester", "name", name="uq_section_identity"),)

    @property
    def label(self) -> str:
        parts = [p for p in (self.branch, f"Sem {self.semester}" if self.semester else "", self.name) if p]
        return " / ".join(parts)


class FacultyAssignment(Base):
    """Faculty X teaches course Y to section Z. Basis of every faculty ownership check."""
    __tablename__ = "faculty_assignments"
    id = Column(Integer, primary_key=True, index=True)
    faculty_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=utcnow)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    __table_args__ = (UniqueConstraint("faculty_id", "course_id", "section_id", name="uq_faculty_assignment"),)

    course = relationship("Course")
    section = relationship("Section")
