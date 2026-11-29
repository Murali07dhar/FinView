"""Password hashing, server-side sessions, role checks and login throttling."""
import hashlib
import secrets
import time
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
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


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    if token:
        s = db.scalar(select(UserSession).where(UserSession.token_hash == _digest(token)))
        if s and s.expires_at > now() and s.user.is_active:
            return s.user
    raise HTTPException(401, "Sign in required")


def require(role: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if ROLES.index(user.role) < ROLES.index(role):
            raise HTTPException(403, f"This action requires the {role} role")
        return user
    return dependency


analyst = require("analyst")
admin = require("admin")


def audit(db: Session, user: User, action: str, company=None, detail: str = ""):
    db.add(AuditLog(user_email=user.email, action=action, company_id=company.id if company else None,
                    company_name=company.name if company else "", detail=detail[:500]))
