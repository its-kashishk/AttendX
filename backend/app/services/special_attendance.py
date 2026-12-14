"""
Future Scope — Special Attendance & Document Processing (Scaffold)
Not a dependency of core webcam workflow.
Provides extension interface for:
- Special attendance request form
- Document upload + OCR (Tesseract) + NLP extraction
- Seminar list import
- NL queries
Currently stubbed with TODOs and documented in docs/FUTURE_SCOPE.md
"""
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from datetime import datetime

# Future model sketch (not migrated yet):
# class SpecialAttendanceRequest(Base):
#     __tablename__ = "special_attendance_requests"
#     id = Column(Integer, primary_key=True)
#     student_id = Column(Integer, ForeignKey("students.id"))
#     reason = Column(Text)
#     document_path = Column(String)
#     extracted_fields = Column(Text)  # JSON
#     status = Column(String, default="pending")
#     created_at = Column(DateTime, default=datetime.utcnow)

def extract_text_ocr(image_path: str) -> str:
    """TODO: integrate pytesseract. Returns placeholder."""
    return "[OCR_NOT_IMPLEMENTED] Upload document to enable Tesseract extraction. See docs/FUTURE_SCOPE.md"

def parse_nl_query(query: str) -> dict:
    """Very simple rule-based NL parser for demo."""
    q = query.lower()
    if "below" in q and "%" in q:
        return {"intent": "low_attendance", "threshold": 75}
    if "pending" in q:
        return {"intent": "pending_requests"}
    if "import" in q:
        return {"intent": "import_list"}
    return {"intent": "unknown", "raw": query}
