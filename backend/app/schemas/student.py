from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class StudentCreate(BaseModel):
    college_id: str = Field(min_length=1, max_length=40)
    full_name: str = Field(min_length=1, max_length=120)
    branch: str = Field(min_length=1, max_length=50)
    semester: str = Field(min_length=1, max_length=10)
    section: str = Field(min_length=1, max_length=20)
    email: Optional[str] = Field(default=None, max_length=254)


class StudentUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    branch: Optional[str] = Field(default=None, min_length=1, max_length=50)
    semester: Optional[str] = Field(default=None, min_length=1, max_length=10)
    section: Optional[str] = Field(default=None, min_length=1, max_length=20)
    email: Optional[str] = Field(default=None, max_length=254)


class StudentOut(BaseModel):
    id: int
    college_id: str
    full_name: str
    branch: str
    semester: str
    section: str
    section_id: Optional[int] = None
    email: Optional[str]
    enrollment_status: str
    face_enrolled: bool
    enrollment_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class EnrollRequest(BaseModel):
    images: List[str] = Field(min_length=3, max_length=10)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
