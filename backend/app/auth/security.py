"""JWT creation/validation and the `get_current_user` dependency.

Tokens carry: sub (user id), tv (token_version), jti (unique id), iat, exp.
A token is rejected when it is expired, its jti was revoked by logout, the
user's token_version has changed (password change / deactivation), or the
account is inactive.
"""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password, verify_password  # noqa: F401  (re-exported)
from app.core.config import get_settings
from app.database.database import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)
get_password_hash = hash_password  # backwards-compatible name

_CREDENTIALS = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated",
                             headers={"WWW-Authenticate": "Bearer"})


def create_access_token(user) -> tuple[str, datetime]:
    s = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=s.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user.id), "tv": int(user.token_version or 0), "jti": uuid.uuid4().hex,
               "iat": int(now.timestamp()), "exp": int(exp.timestamp()), "role": user.role}
    return jwt.encode(payload, s.SECRET_KEY, algorithm=s.JWT_ALGORITHM), exp


def decode_token(token: str) -> dict:
    s = get_settings()
    return jwt.decode(token, s.SECRET_KEY, algorithms=[s.JWT_ALGORITHM])


def get_current_user(token: str | None = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    from app.models.user import RevokedToken, User
    if not token:
        raise _CREDENTIALS
    try:
        payload = decode_token(token)
        user_id = int(payload.get("sub"))
        jti = payload.get("jti")
        tv = int(payload.get("tv", -1))
    except (JWTError, TypeError, ValueError):
        raise _CREDENTIALS
    if not jti or db.get(RevokedToken, jti) is not None:
        raise _CREDENTIALS
    user = db.get(User, user_id)
    if user is None or int(user.token_version or 0) != tv:
        raise _CREDENTIALS
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account inactive")
    user._token_payload = payload  # used by logout
    return user


def require_role(allowed_roles):
    allowed = set(allowed_roles)

    def checker(current_user=Depends(get_current_user)):
        if current_user.role not in allowed:
            raise HTTPException(status_code=403, detail="Not enough permissions")
        return current_user
    return checker


require_staff = require_role(["admin", "faculty"])
require_admin = require_role(["admin"])
