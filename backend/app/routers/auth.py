from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import security as sec
from ..config import settings
from ..db import get_db
from ..models import User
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
        raise HTTPException(401, "Incorrect email or password")
    sec.throttle_clear(key)
    token = sec.create_session(db, user)
    db.commit()
    response.set_cookie(sec.COOKIE, token, httponly=True, samesite="strict", secure=settings.cookie_secure,
                        max_age=settings.session_ttl_hours * 3600, path="/")
    return user_out(user)


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(sec.COOKIE)
    if token:
        sec.end_session(db, token)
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
        raise HTTPException(400, "Current password is incorrect")
    db.get(User, user.id).password_hash = sec.hash_password(body.new_password)
    sec.end_user_sessions(db, user.id, keep_token=request.cookies.get(sec.COOKIE))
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
    sec.audit(db, actor, "user_created", detail=f"{email} ({body.role})")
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
    sec.audit(db, actor, "user_updated", detail=u.email)
    db.commit()
    return user_out(u)
