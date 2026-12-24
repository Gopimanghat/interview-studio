from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from urllib.parse import urlsplit

import bcrypt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import DemoSessionLocal, get_db
from app.models.auth import AuthSession, User


AUTH_COOKIE = "interview_session"


@dataclass
class AccessContext:
    mode: str
    user_id: str | None = None
    demo_session_id: str | None = None
    csrf_token: str | None = None


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_password(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise HTTPException(status_code=422, detail="Password must not exceed 72 bytes")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def normalize_email(email: str) -> str:
    return email.strip().lower()


def parse_cookie(cookie: str | None) -> tuple[str, str] | None:
    if not cookie or "." not in cookie:
        return None
    session_id, secret = cookie.split(".", 1)
    if not session_id or not secret:
        return None
    return session_id, secret


def create_auth_session(
    db: Session,
    mode: str,
    user_id: str | None = None,
    demo_session_id: str | None = None,
) -> tuple[str, AuthSession]:
    settings = get_settings()
    session_id = secrets.token_urlsafe(24)
    secret = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    ttl = timedelta(hours=settings.session_ttl_hours)
    if mode == "demo":
        ttl = timedelta(minutes=settings.demo_ttl_minutes)
    record = AuthSession(
        id=session_id,
        token_hash=hashlib.sha256(secret.encode("utf-8")).hexdigest(),
        csrf_token=csrf_token,
        mode=mode,
        user_id=user_id,
        demo_session_id=demo_session_id,
        expires_at=utcnow() + ttl,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return f"{session_id}.{secret}", record


def require_access(request: Request, db: Session = Depends(get_db)) -> AccessContext:
    cookie = request.cookies.get(AUTH_COOKIE)
    parsed = parse_cookie(cookie)
    if not parsed:
        raise HTTPException(status_code=401, detail="Authentication required")
    session_id, secret = parsed
    record = db.get(AuthSession, session_id)
    if not record:
        raise HTTPException(status_code=401, detail="Authentication required")
    if record.expires_at <= utcnow():
        db.delete(record)
        db.commit()
        raise HTTPException(status_code=401, detail="Session expired")
    if record.token_hash != hashlib.sha256(secret.encode("utf-8")).hexdigest():
        raise HTTPException(status_code=401, detail="Authentication required")
    if record.mode == "preauth":
        raise HTTPException(status_code=401, detail="Authentication required")
    if record.mode == "user":
        user = db.get(User, record.user_id)
        if not user or user.status != "active":
            db.delete(record)
            db.commit()
            raise HTTPException(status_code=401, detail="Account is unavailable")
    return AccessContext(
        mode=record.mode,
        user_id=record.user_id,
        demo_session_id=record.demo_session_id,
        csrf_token=record.csrf_token,
    )


def require_csrf(request: Request, access: AccessContext = Depends(require_access)) -> AccessContext:
    origin = request.headers.get("origin")
    if origin:
        expected = f"{request.url.scheme}://{request.url.netloc}"
        if urlsplit(origin).scheme + "://" + urlsplit(origin).netloc != expected:
            raise HTTPException(status_code=403, detail="Invalid request origin")
    supplied = request.headers.get("x-csrf-token")
    if not supplied:
        raise HTTPException(status_code=403, detail="CSRF token required")
    if not secrets.compare_digest(supplied, access.csrf_token or ""):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    return access


def require_preauth_access(request: Request, db: Session = Depends(get_db)) -> tuple[AccessContext, AuthSession]:
    cookie = request.cookies.get(AUTH_COOKIE)
    parsed = parse_cookie(cookie)
    if not parsed:
        raise HTTPException(status_code=401, detail="A secure session is unavailable")
    session_id, secret = parsed
    record = db.get(AuthSession, session_id)
    if not record or record.expires_at <= utcnow():
        raise HTTPException(status_code=401, detail="Session expired")
    if record.token_hash != hashlib.sha256(secret.encode("utf-8")).hexdigest():
        raise HTTPException(status_code=401, detail="Invalid session")
    if record.mode not in ("preauth", "user", "demo"):
        raise HTTPException(status_code=401, detail="Invalid session")
    return AccessContext(
        mode=record.mode,
        user_id=record.user_id,
        demo_session_id=record.demo_session_id,
        csrf_token=record.csrf_token,
    ), record


def get_work_db(
    request: Request,
    db: Session = Depends(get_db),
):
    access = require_access(request, db)
    if access.mode == "demo":
        work_db = DemoSessionLocal()
        try:
            yield work_db
        finally:
            work_db.close()
        return
    try:
        yield db
    finally:
        pass


def authorize_candidate(candidate, access: AccessContext) -> None:
    if access.mode == "demo":
        if candidate.guest_session_id != access.demo_session_id:
            raise HTTPException(status_code=404, detail="Candidate not found")
        return
    if candidate.user_id != access.user_id:
        raise HTTPException(status_code=404, detail="Candidate not found")

