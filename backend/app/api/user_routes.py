from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.auth_routes import user_public
from app.auth.passwords import hash_password, password_problems
from app.auth.security import require_admin
from app.database.database import get_db
from app.models._common import utcnow
from app.models.student import Student
from app.models.user import ROLES, User
from app.services.audit_service import log_audit

router = APIRouter(prefix="/api/users", tags=["users"])


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    full_name: str = Field(min_length=1, max_length=120)
    role: str = "faculty"
    password: str = Field(min_length=1, max_length=256)
    student_id: Optional[int] = None


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    role: Optional[str] = None
    student_id: Optional[int] = None


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=1, max_length=256)


def _validate_role_link(db, role, student_id, user_id=None):
    if role not in ROLES:
        raise HTTPException(422, f"role must be one of {', '.join(ROLES)}")
    if role == "student":
        if not student_id or db.get(Student, student_id) is None:
            raise HTTPException(422, "Student accounts must be linked to an existing student record")
        other = db.query(User).filter(User.student_id == student_id, User.id != (user_id or -1)).first()
        if other:
            raise HTTPException(409, "That student record is already linked to another account")
    elif student_id:
        raise HTTPException(422, "Only student accounts can be linked to a student record")


def _get(db, user_id) -> User:
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    return u


@router.get("/")
def list_users(role: Optional[str] = None, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    return [user_public(u) for u in q.order_by(User.role, User.full_name).all()]


@router.post("/", status_code=201)
def create_user(payload: UserCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    email = payload.email.strip().lower()
    if "@" not in email:
        raise HTTPException(422, "Invalid email")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "A user with this email already exists")
    _validate_role_link(db, payload.role, payload.student_id)
    problems = password_problems(payload.password)
    if problems:
        raise HTTPException(422, " ".join(problems))
    u = User(email=email, full_name=payload.full_name.strip(), role=payload.role,
             hashed_password=hash_password(payload.password), is_active=True,
             student_id=payload.student_id if payload.role == "student" else None)
    db.add(u)
    db.flush()
    log_audit(db, admin, "user.created", "user", u.id, details={"email": email, "role": u.role})
    db.commit()
    return user_public(u)


@router.patch("/{user_id}")
def update_user(user_id: int, payload: UserUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = _get(db, user_id)
    data = payload.model_dump(exclude_unset=True)
    role = data.get("role", u.role)
    student_id = data.get("student_id", u.student_id if role == "student" else None)
    if u.id == admin.id and role != "admin":
        raise HTTPException(409, "You cannot remove your own administrator role")
    _validate_role_link(db, role, student_id, u.id)
    before = {"full_name": u.full_name, "role": u.role, "student_id": u.student_id}
    if "full_name" in data:
        u.full_name = data["full_name"].strip()
    if role != u.role:
        u.token_version = int(u.token_version or 0) + 1
    u.role, u.student_id = role, student_id if role == "student" else None
    log_audit(db, admin, "user.updated", "user", u.id, details={"before": before, "after": data})
    db.commit()
    return user_public(u)


@router.post("/{user_id}/deactivate")
def deactivate_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = _get(db, user_id)
    if u.id == admin.id:
        raise HTTPException(409, "You cannot deactivate your own account")
    u.is_active = False
    u.token_version = int(u.token_version or 0) + 1   # revoke all tokens immediately
    log_audit(db, admin, "user.deactivated", "user", u.id)
    db.commit()
    return user_public(u)


@router.post("/{user_id}/activate")
def activate_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = _get(db, user_id)
    u.is_active = True
    log_audit(db, admin, "user.activated", "user", u.id)
    db.commit()
    return user_public(u)


@router.post("/{user_id}/reset-password")
def reset_password(user_id: int, payload: PasswordReset, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = _get(db, user_id)
    problems = password_problems(payload.new_password)
    if problems:
        raise HTTPException(422, " ".join(problems))
    u.hashed_password = hash_password(payload.new_password)
    u.token_version = int(u.token_version or 0) + 1
    u.password_changed_at = utcnow()
    log_audit(db, admin, "user.password_reset", "user", u.id)
    db.commit()
    return {"message": "Password reset; the user's existing sessions were signed out."}
