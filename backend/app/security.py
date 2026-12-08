"""Password hashing, server-side sessions, role checks and login throttling."""
import hashlib
import secrets
import time
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .integrity import audit_hash
from .models import AuditLog, User, UserSession, now

COOKIE = "finlens_session"
ROLES = ("viewer", "analyst", "admin")
MIN_PASSWORD = 10
_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash("not-a-real-password")
_failures: dict[tuple, list[float]] = {}
MAX_FAILURES, WINDOW = 5, 900


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters")
    return _hasher.hash(password)


def verify_password(password: str, stored: str | None) -> bool:
    try:
        return _hasher.verify(stored or _DUMMY_HASH, password) and stored is not None
    except (VerificationError, InvalidHashError):
        return False


def throttle_check(key: tuple):
    recent = [t for t in _failures.get(key, []) if time.monotonic() - t < WINDOW]
    _failures[key] = recent
    if len(recent) >= MAX_FAILURES:
        raise HTTPException(429, "Too many failed sign-in attempts. Try again in 15 minutes.")


def throttle_fail(key: tuple):
    _failures.setdefault(key, []).append(time.monotonic())


def throttle_failures(key: tuple) -> int:
    return len(_failures.get(key, []))


def throttle_clear(key: tuple):
    _failures.pop(key, None)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.execute(delete(UserSession).where(UserSession.expires_at < now()))
    db.add(UserSession(token_hash=_digest(token), user_id=user.id,
                       expires_at=now() + timedelta(hours=settings.session_ttl_hours)))
    return token


def end_session(db: Session, token: str):
    db.execute(delete(UserSession).where(UserSession.token_hash == _digest(token)))


def end_user_sessions(db: Session, user_id: int, keep_token: str | None = None):
    q = delete(UserSession).where(UserSession.user_id == user_id)
    if keep_token:
        q = q.where(UserSession.token_hash != _digest(keep_token))
    db.execute(q)


def session_user(db: Session, token: str | None) -> User | None:
    if token:
        s = db.scalar(select(UserSession).where(UserSession.token_hash == _digest(token)))
        if s and s.expires_at > now() and s.user.is_active:
            return s.user
    return None


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = session_user(db, request.cookies.get(COOKIE))
    if user:
        return user
    raise HTTPException(401, "Sign in required")


def require(role: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if ROLES.index(user.role) < ROLES.index(role):
            raise HTTPException(403, f"This action requires the {role} role")
        return user
    return dependency


analyst = require("analyst")
admin = require("admin")


_SECRET_WORDS = ("password", "token", "secret", "hash")


def diff(old: dict, new: dict, fields) -> list[dict]:
    """Old and new values of the fields that differ. Secret-looking fields are never recorded."""
    return [{"field": f, "old": None if old.get(f) is None else str(old.get(f)),
             "new": None if new.get(f) is None else str(new.get(f))}
            for f in fields if f in new and old.get(f) != new.get(f)
            and not any(w in f.lower() for w in _SECRET_WORDS)]


def _lock_audit_chain(db: Session):
    """Two requests must not extend the chain from the same previous entry. Taking the database
    write lock first serialises them (SQLite: single writer; PostgreSQL: advisory lock)."""
    name = db.get_bind().dialect.name
    if name == "sqlite":
        db.execute(text("UPDATE audit_log SET id = id WHERE id = -1"))
    elif name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(7305001)"))


def audit(db: Session, user: User | None, action: str, company=None, detail: str = "",
          changes: list[dict] | None = None, email: str = ""):
    """Append one tamper-evident entry: who (and in which role), what, when, and old -> new values.
    `email` is used when there is no signed-in user (failed sign-in)."""
    _lock_audit_chain(db)
    previous = db.scalar(select(AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1)) or ""
    safe = [c for c in (changes or []) if not any(w in str(c.get("field", "")).lower() for w in _SECRET_WORDS)]
    entry = AuditLog(
        at=now(), user_email=user.email if user else (email or "anonymous"), actor_role=user.role if user else "",
        action=action, company_id=company.id if company else None, company_name=company.name if company else "",
        detail=detail[:500], changes=safe or None, prev_hash=previous)
    entry.entry_hash = audit_hash(previous, entry)
    db.add(entry)
    db.flush()
