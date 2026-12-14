# Future Scope

Special attendance, OCR/NLP scaffolded.

- SpecialAttendanceRequest (student_id, reason, document_path, extracted_fields, status)
- OCR: pytesseract on uploaded docs
- NLP: extract dates, event names
- Seminar import: CSV attendance list → match college_id
- NL queries: "Show students below 75%" → rule parser in backend/app/services/special_attendance.py

Not dependencies of core webcam workflow. Interface documented, implementation TODO.
