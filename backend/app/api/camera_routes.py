"""Camera-provider discovery and connectivity probe (no frames are stored)."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.auth.security import require_staff
from app.models.user import User
from app.services import camera_service

router = APIRouter(prefix="/api/cameras", tags=["cameras"])


class ProbeIn(BaseModel):
    kind: str = Field(pattern="^(webcam|esp32|rtsp|mock)$")
    source: str = Field(min_length=1, max_length=500)


@router.get("/providers")
def providers(user: User = Depends(require_staff)):
    return camera_service.providers()


@router.post("/probe")
def probe(payload: ProbeIn, user: User = Depends(require_staff)):
    return camera_service.probe(payload.kind, payload.source)
