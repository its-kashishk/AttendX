from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password, password_problems, verify_password
from app.auth.security import create_access_token, get_current_user
from app.database.database import get_db
from app.models._common import utcnow
from app.models.user import RevokedToken, User
from app.services import rate_limit
from app.services.audit_service import log_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


def user_public(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
            "is_active": bool(u.is_active), "student_id": u.student_id,
            "created_at": u.created_at, "last_login_at": u.last_login_at}


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    client = request.client.host if request.client else "unknown"
    keys = [f"email:{email}", f"ip:{client}"]
    wait = rate_limit.retry_after(keys)
    if wait:
        raise HTTPException(429, f"Too many failed login attempts. Try again in {wait // 60 + 1} minute(s).",
                            headers={"Retry-After": str(wait)})
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        rate_limit.record_failure(keys)
        log_audit(db, None, "auth.login_failed", "user", user.id if user else None,
                  actor_email=email, details={"client": client}, commit=True)
        raise HTTPException(401, "Incorrect email or password")
    if not user.is_active:
        log_audit(db, user, "auth.login_blocked_inactive", "user", user.id, commit=True)
        raise HTTPException(403, "Account inactive")
    rate_limit.clear(keys)
    token, exp = create_access_token(user)
    user.last_login_at = utcnow()
    log_audit(db, user, "auth.login", "user", user.id)
    db.commit()
    return {"access_token": token, "token_type": "bearer", "expires_at": exp.isoformat(), "user": user_public(user)}


@router.post("/logout")
def logout(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    p = current_user._token_payload
    exp = datetime.fromtimestamp(p["exp"], tz=timezone.utc).replace(tzinfo=None)
    db.add(RevokedToken(jti=p["jti"], user_id=current_user.id, expires_at=exp))
    db.query(RevokedToken).filter(RevokedToken.expires_at < utcnow()).delete()   # housekeeping
    log_audit(db, current_user, "auth.logout", "user", current_user.id)
    db.commit()
    return {"message": "Logged out"}


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return user_public(current_user)


@router.post("/change-password")
def change_password(payload: PasswordChange, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    if not verify_password(payload.current_password, current_user.hashed_password):
        log_audit(db, current_user, "auth.password_change_failed", "user", current_user.id, commit=True)
        raise HTTPException(400, "Current password is incorrect")
    problems = password_problems(payload.new_password)
    if problems:
        raise HTTPException(422, " ".join(problems))
    if verify_password(payload.new_password, current_user.hashed_password):
        raise HTTPException(422, "New password must differ from the current password")
    current_user.hashed_password = hash_password(payload.new_password)
    current_user.token_version = int(current_user.token_version or 0) + 1   # signs out every session
    current_user.password_changed_at = utcnow()
    log_audit(db, current_user, "auth.password_changed", "user", current_user.id)
    db.commit()
    return {"message": "Password changed. Please sign in again."}
