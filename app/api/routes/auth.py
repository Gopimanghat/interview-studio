from datetime import datetime, timedelta
import secrets
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.auth import (
    AUTH_COOKIE,
    AccessContext,
    create_auth_session,
    hash_password,
    normalize_email,
    require_access,
    require_preauth_access,
    utcnow,
    verify_password,
)
from app.core.config import get_settings
from app.core.security import new_id
from app.db.session import get_db
from app.models.auth import AuthSession, User
from app.schemas.auth import AuthStatus, AuthUser, LoginRequest, SignupRequest
from app.services.demo_cleanup import cleanup_demo_session

router = APIRouter(prefix="/auth", tags=["authentication"])

login_attempts: dict[str, list[datetime]] = {}


def set_session_cookie(response: Response, value: str, mode: str = "preauth") -> None:
    settings = get_settings()
    max_age = settings.session_ttl_hours * 3600
    if mode == "demo":
        max_age = settings.demo_ttl_minutes * 60
    response.set_cookie(
        key=AUTH_COOKIE,
        value=value,
        httponly=True,
        secure=settings.app_env.lower() == "production",
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=AUTH_COOKIE, httponly=True, samesite="lax", path="/")


def validate_csrf(request: Request, access: AccessContext, db: Session) -> None:
    supplied = request.headers.get("x-csrf-token")
    if not supplied or not secrets.compare_digest(supplied, access.csrf_token or ""):
        raise HTTPException(status_code=403, detail="CSRF token required")
    origin = request.headers.get("origin")
    if origin:
        from urllib.parse import urlsplit
        parsed = urlsplit(origin)
        expected = f"{request.url.scheme}://{request.url.netloc}"
        if f"{parsed.scheme}://{parsed.netloc}" != expected:
            raise HTTPException(status_code=403, detail="Invalid request origin")


@router.get("/csrf")
def get_csrf(request: Request, db: Session = Depends(get_db)):
    from fastapi.responses import JSONResponse
    cookie = request.cookies.get(AUTH_COOKIE)
    parsed = None
    if cookie and "." in cookie:
        session_id, secret = cookie.split(".", 1)
        import hashlib
        record = db.get(AuthSession, session_id)
        if record and record.expires_at > utcnow():
            if record.token_hash == hashlib.sha256(secret.encode("utf-8")).hexdigest():
                parsed = (record, cookie)
    if parsed:
        record, value = parsed
        response = JSONResponse({"csrf_token": record.csrf_token})
        set_session_cookie(response, value, record.mode)
        return response
    value, record = create_auth_session(db, "preauth")
    response = JSONResponse({"csrf_token": record.csrf_token})
    set_session_cookie(response, value, "preauth")
    return response


@router.post("/signup", status_code=201)
def signup(payload: SignupRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    info, session = require_preauth_access(request, db)
    validate_csrf(request, info, db)
    if session.mode == "demo" and session.demo_session_id:
        cleanup_demo_session(session.demo_session_id)
    full_name = payload.full_name.strip()
    if not full_name:
        raise HTTPException(status_code=422, detail="Full name cannot be blank")
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=422, detail="Passwords do not match")
    email = normalize_email(payload.email)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    try:
        password_hash = hash_password(payload.password)
    except HTTPException:
        raise
    user = User(id=new_id("user"), full_name=full_name, email=email, password_hash=password_hash, status="active")
    db.add(user)
    db.flush()
    db.delete(session)
    cookie_value, auth_session = create_auth_session(db, "user", user_id=user.id)
    db.commit()
    set_session_cookie(response, cookie_value, "user")
    return {"authenticated": True, "mode": "user", "user": {"id": user.id, "full_name": user.full_name, "email": user.email}}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    info, old_session = require_preauth_access(request, db)
    validate_csrf(request, info, db)
    if old_session.mode == "demo" and old_session.demo_session_id:
        cleanup_demo_session(old_session.demo_session_id)
    settings = get_settings()
    email = normalize_email(payload.email)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    now = datetime.now()
    attempts = login_attempts.setdefault(email, [])
    attempts[:] = [attempt for attempt in attempts if now - attempt < timedelta(minutes=settings.login_attempt_window_minutes)]
    if len(attempts) >= settings.login_attempt_limit:
        raise HTTPException(status_code=429, detail="Too many login attempts. Please try again later.")
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash) or user.status != "active":
        attempts.append(now)
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    login_attempts.pop(email, None)
    db.delete(old_session)
    cookie_value, auth_session = create_auth_session(db, "user", user_id=user.id)
    set_session_cookie(response, cookie_value, "user")
    return {"authenticated": True, "mode": "user", "user": {"id": user.id, "full_name": user.full_name, "email": user.email}}


@router.post("/demo")
def start_demo(request: Request, response: Response, db: Session = Depends(get_db)):
    info, old_session = require_preauth_access(request, db)
    validate_csrf(request, info, db)
    demo_session_id = new_id("demo")
    db.delete(old_session)
    cookie_value, auth_session = create_auth_session(db, "demo", demo_session_id=demo_session_id)
    set_session_cookie(response, cookie_value, "demo")
    return {"authenticated": True, "mode": "demo", "demo_session_id": demo_session_id}


@router.get("/me", response_model=AuthStatus)
def auth_me(access: AccessContext = Depends(require_access), db: Session = Depends(get_db)):
    if access.mode == "demo":
        return AuthStatus(authenticated=True, mode="demo", user=None)
    user = db.get(User, access.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return AuthStatus(
        authenticated=True,
        mode="user",
        user=AuthUser(id=user.id, full_name=user.full_name, email=user.email),
    )


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    cookie = request.cookies.get(AUTH_COOKIE)
    if cookie and "." in cookie:
        session_id, secret = cookie.split(".", 1)
        record = db.get(AuthSession, session_id)
        if record:
            import hashlib
            if record.token_hash == hashlib.sha256(secret.encode("utf-8")).hexdigest():
                if record.mode == "demo" and record.demo_session_id:
                    cleanup_demo_session(record.demo_session_id)
                db.delete(record)
                db.commit()
    clear_session_cookie(response)
    return {"logged_out": True}
