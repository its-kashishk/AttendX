import logging
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
BACKEND_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (ROOT, BACKEND_ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

from app.core.config import get_settings  # noqa: E402  (raises ConfigError on unsafe secret)
from app.core.middleware import RequestSizeLimitMiddleware, SecurityHeadersMiddleware  # noqa: E402

settings = get_settings()
log = logging.getLogger("attendance")

from app.api import (analytics_routes, attendance_routes, audit_routes, auth_routes, camera_routes,  # noqa: E402
                     cctv_routes, course_routes, recognition_routes, report_routes, session_routes,
                     settings_routes, student_routes, unknown_face_routes, user_routes)

app = FastAPI(title="AI-Based Face Recognition Attendance Management System", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,              # bearer tokens, no cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition", "Retry-After"],
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestSizeLimitMiddleware, max_bytes=settings.MAX_REQUEST_SIZE_MB * 1024 * 1024)

for r in (auth_routes, user_routes, student_routes, session_routes, course_routes, recognition_routes,
          attendance_routes, report_routes, cctv_routes, audit_routes, analytics_routes, settings_routes,
          unknown_face_routes, camera_routes):
    app.include_router(r.router)


@app.on_event("startup")
def _check_schema():
    if settings.APP_ENV == "test":
        return
    from app.cli import HEAD_REVISION, current_revision
    from app.database.database import engine
    state = current_revision(engine)
    if state != HEAD_REVISION:
        raise RuntimeError(f"Database schema is '{state}', expected '{HEAD_REVISION}'. "
                           "Stop the server and run:  python -m app.cli migrate")


@app.get("/")
def root():
    return {"message": "AI-Based Face Recognition Attendance Management System API", "docs": "/docs"}


@app.get("/health")
def health():
    from app.services.ml_runtime import model_status
    return {"status": "ok", "model": model_status()}
