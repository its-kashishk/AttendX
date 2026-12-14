"""Audit logging. Never pass passwords, tokens, images or embeddings here."""
import json

from sqlalchemy.orm import Session

from app.models._common import utcnow
from app.models.audit import AuditLog

_FORBIDDEN_KEYS = {"password", "token", "access_token", "embedding", "image", "images", "secret"}


def _clean(details):
    if details is None:
        return None
    if isinstance(details, dict):
        details = {k: v for k, v in details.items() if k.lower() not in _FORBIDDEN_KEYS}
        return json.dumps(details, default=str)[:4000]
    return str(details)[:4000]


def log_audit(db: Session, actor=None, action: str = "", record_type=None, record_id=None, reason=None,
              details=None, policy_version="v1.0", actor_id=None, actor_email=None, commit: bool = False):
    """Adds an audit row to the current transaction. Callers normally commit once together
    with the change being audited, so the change and its audit entry succeed or fail together."""
    entry = AuditLog(
        actor_id=actor.id if actor is not None else actor_id,
        actor_email=actor.email if actor is not None else actor_email,
        action=action, record_type=record_type,
        record_id=str(record_id) if record_id is not None else None,
        reason=reason, details=_clean(details), policy_version=policy_version, timestamp=utcnow())
    db.add(entry)
    if commit:
        db.commit()
    return entry
