from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import security as sec
from ..config import settings
from ..db import get_db
from ..models import AuditLog, User
from ..services.integrity_check import verify
from ..schemas import LoginIn, PasswordChange, UserIn, UserPatch

router = APIRouter(prefix="/api")


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "is_active": u.is_active}


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    key = (email, request.client.host if request.client else "")
    sec.throttle_check(key)
    user = db.scalar(select(User).where(User.email == email))
    valid = sec.verify_password(body.password, user.password_hash if user else None)
    if not valid or not user.is_active:
        sec.throttle_fail(key)
        # The typed email is recorded only when it belongs to an account: people sometimes type a
        # password into the email box, and that must never reach the log.
        why = ("account disabled" if user and valid else "wrong password") if user else "unknown account"
        sec.audit(db, user if user and valid else None, "login_failed", detail=why,
                  email=email if user else "unknown")
        if sec.throttle_failures(key) >= sec.MAX_FAILURES:
            sec.audit(db, None, "login_locked", detail="too many failed attempts; locked for 15 minutes",
                      email=email if user else "unknown")
        db.commit()
        raise HTTPException(401, "Incorrect email or password")
    sec.throttle_clear(key)
    token = sec.create_session(db, user)
    sec.audit(db, user, "login_succeeded")
    db.commit()
    response.set_cookie(sec.COOKIE, token, httponly=True, samesite="strict", secure=settings.cookie_secure,
                        max_age=settings.session_ttl_hours * 3600, path="/")
    return user_out(user)


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(sec.COOKIE)
    if token:
        who = sec.session_user(db, token)
        sec.end_session(db, token)
        if who:
            sec.audit(db, who, "logout")
        db.commit()
    response.delete_cookie(sec.COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(sec.current_user)):
    return user_out(user)


@router.post("/auth/password")
def change_password(body: PasswordChange, request: Request, user: User = Depends(sec.current_user),
                    db: Session = Depends(get_db)):
    key = ("pw", user.id)
    sec.throttle_check(key)
    if not sec.verify_password(body.current_password, user.password_hash):
        sec.throttle_fail(key)
        sec.audit(db, user, "password_change_failed", detail="current password was incorrect")
        db.commit()
        raise HTTPException(400, "Current password is incorrect")
    db.get(User, user.id).password_hash = sec.hash_password(body.new_password)
    sec.end_user_sessions(db, user.id, keep_token=request.cookies.get(sec.COOKIE))
    sec.audit(db, user, "password_changed", detail="other sessions were signed out")
    db.commit()
    return {"ok": True}


@router.get("/users")
def list_users(_: User = Depends(sec.admin), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.email))]


@router.post("/users", status_code=201)
def create_user(body: UserIn, actor: User = Depends(sec.admin), db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "A user with this email already exists")
    u = User(email=email, name=body.name, role=body.role, password_hash=sec.hash_password(body.password))
    db.add(u)
    sec.audit(db, actor, "user_created", detail=f"{email} ({body.role})",
              changes=[{"field": "email", "old": None, "new": email}, {"field": "role", "old": None, "new": body.role}])
    db.commit()
    return user_out(u)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserPatch, request: Request, actor: User = Depends(sec.admin),
                db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    losing_admin = u.role == "admin" and u.is_active and (
        (body.role and body.role != "admin") or body.is_active is False)
    active_admins = select(User.id).where(User.role == "admin", User.is_active)
    if losing_admin:
        db.execute(active_admins.with_for_update())     # row locks on databases that support them
    before = {"role": u.role, "is_active": u.is_active}
    if body.role:
        u.role = body.role
    if body.is_active is not None:
        u.is_active = body.is_active
    if body.password:
        u.password_hash = sec.hash_password(body.password)
    if losing_admin:
        # Count AFTER writing: the write lock serialises concurrent demotions.
        db.flush()
        if db.scalar(select(func.count()).select_from(active_admins.subquery())) == 0:
            db.rollback()
            raise HTTPException(409, "At least one active administrator is required")
    if body.password or body.is_active is False:
        sec.end_user_sessions(db, u.id, keep_token=request.cookies.get(sec.COOKIE) if u.id == actor.id else None)
    changes = sec.diff(before, {"role": u.role, "is_active": u.is_active}, ("role", "is_active"))
    if changes:
        action = "user_deactivated" if body.is_active is False else "user_activated" if body.is_active else "user_role_changed"
        sec.audit(db, actor, action, detail=u.email, changes=changes)
    if body.password:
        sec.audit(db, actor, "user_password_reset", detail=f"{u.email} (all of their sessions were ended)")
    db.commit()
    return user_out(u)


@router.get("/audit")
def audit_log(limit: int = 200, action: str = "", _: User = Depends(sec.admin), db: Session = Depends(get_db)):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(max(1, min(limit, 1000)))
    if action:
        q = q.where(AuditLog.action == action)
    return [{"id": a.id, "at": a.at.isoformat(timespec="seconds") + "Z", "user": a.user_email, "role": a.actor_role,
             "action": a.action, "company": a.company_name, "detail": a.detail,
             "changes": [c for c in (a.changes or []) if not str(c.get("field", "")).startswith("version ")]}
            for a in db.scalars(q)]


@router.get("/integrity")
def integrity(user: User = Depends(sec.admin), db: Session = Depends(get_db)):
    """Recompute every stored hash. Read-only; nothing is changed."""
    result = verify(db)
    sec.audit(db, user, "integrity_checked", detail="passed" if result["ok"] else f"{len(result['problems'])} problem(s)")
    db.commit()
    return result
