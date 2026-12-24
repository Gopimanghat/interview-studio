from contextlib import asynccontextmanager
import asyncio
import hashlib

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from app.db.base import Base
from app.db.session import engine, demo_engine, get_db, SessionLocal
import app.models
from app.models.auth import AuthSession
from app.auth import AccessContext, authorize_candidate, get_work_db, require_csrf
from app.models.candidate import Candidate
from app.api.routes import candidates, resumes, interviews, results
from app.api.routes import auth as auth_routes
from app.services.demo_cleanup import cleanup_demo_session
from app.auth import AUTH_COOKIE, parse_cookie, utcnow


def ensure_sqlite_columns() -> None:
    with engine.begin() as connection:
        candidate_columns = {
            row[1] for row in connection.exec_driver_sql("PRAGMA table_info(candidates)").all()
        }
        if "user_id" not in candidate_columns:
            connection.exec_driver_sql("ALTER TABLE candidates ADD COLUMN user_id VARCHAR")
        if "guest_session_id" not in candidate_columns:
            connection.exec_driver_sql("ALTER TABLE candidates ADD COLUMN guest_session_id VARCHAR")
        session_columns = {
            row[1] for row in connection.exec_driver_sql("PRAGMA table_info(interview_sessions)").all()
        }
        if "updated_at" not in session_columns:
            connection.exec_driver_sql(
                "ALTER TABLE interview_sessions ADD COLUMN updated_at DATETIME"
            )
            connection.exec_driver_sql(
                "UPDATE interview_sessions SET updated_at = COALESCE(created_at, CURRENT_TIMESTAMP)"
            )
            connection.exec_driver_sql(
                "UPDATE interview_sessions SET updated_at = COALESCE(created_at, CURRENT_TIMESTAMP)"
            )
    with demo_engine.begin() as connection:
        candidate_columns = {
            row[1] for row in connection.exec_driver_sql("PRAGMA table_info(candidates)").all()
        }
        if "user_id" not in candidate_columns:
            connection.exec_driver_sql("ALTER TABLE candidates ADD COLUMN user_id VARCHAR")
        if "guest_session_id" not in candidate_columns:
            connection.exec_driver_sql("ALTER TABLE candidates ADD COLUMN guest_session_id VARCHAR")
        session_columns = {
            row[1] for row in connection.exec_driver_sql("PRAGMA table_info(interview_sessions)").all()
        }
        if "updated_at" not in session_columns:
            connection.exec_driver_sql(
                "ALTER TABLE interview_sessions ADD COLUMN updated_at DATETIME"
            )
            connection.exec_driver_sql(
                "UPDATE interview_sessions SET updated_at = COALESCE(created_at, CURRENT_TIMESTAMP)"
            )


async def cleanup_expired_sessions() -> None:
    while True:
        await asyncio.sleep(300)
        db = SessionLocal()
        try:
            expired = db.query(AuthSession).filter(AuthSession.expires_at <= utcnow()).all()
            for record in expired:
                if record.mode == "demo" and record.demo_session_id:
                    cleanup_demo_session(record.demo_session_id)
                db.delete(record)
            db.commit()
        finally:
            db.close()


Base.metadata.create_all(bind=engine)
Base.metadata.create_all(bind=demo_engine)
ensure_sqlite_columns()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(cleanup_expired_sessions())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

app = FastAPI(
    title="AI Interview Practice Platform",
    version="1.0",
    description="A local MVP for resume-aware text and avatar interview practice.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(candidates.router, prefix="/api/v1")
app.include_router(resumes.router, prefix="/api/v1")
app.include_router(interviews.router, prefix="/api/v1")
app.include_router(results.router, prefix="/api/v1")
app.include_router(auth_routes.router, prefix="/api/v1")


def has_valid_session(request: Request) -> bool:
    cookie = request.cookies.get(AUTH_COOKIE)
    parsed = parse_cookie(cookie)
    if not parsed:
        return False
    session_id, secret = parsed
    db = SessionLocal()
    try:
        record = db.get(AuthSession, session_id)
        if not record or record.expires_at <= utcnow():
            return False
        if record.mode == "preauth":
            return False
        return record.token_hash == hashlib.sha256(secret.encode("utf-8")).hexdigest()
    finally:
        db.close()


@app.middleware("http")
async def protect_application_routes(request: Request, call_next):
    path = request.url.path
    if path == "/app" or path.startswith("/app/"):
        if not has_valid_session(request):
            return RedirectResponse(url="/login", status_code=302)
    return await call_next(request)


@app.get("/", include_in_schema=False)
def landing_page():
    return FileResponse("frontend/landing/index.html")


@app.get("/app", include_in_schema=False)
@app.get("/app/", include_in_schema=False)
def interview_app():
    return FileResponse("frontend/index.html")


@app.get("/login", include_in_schema=False)
def login_page():
    return FileResponse("frontend/auth/login.html")


@app.get("/signup", include_in_schema=False)
def signup_page():
    return FileResponse("frontend/auth/signup.html")


@app.delete("/api/v1/sessions/{session_id}")
def delete_session(session_id: str, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_csrf)):
    from app.models.interview import InterviewSession
    from app.models.interview import InterviewQuestion
    from app.models.answer import InterviewAnswer, Evaluation, Resume
    session = db.get(InterviewSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    candidate = db.get(Candidate, session.candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_candidate(candidate, access)
    db.query(Evaluation).filter(Evaluation.session_id == session_id).delete(synchronize_session=False)
    db.query(InterviewAnswer).filter(InterviewAnswer.session_id == session_id).delete(synchronize_session=False)
    db.query(InterviewQuestion).filter(InterviewQuestion.session_id == session_id).delete(synchronize_session=False)
    resume_id = session.resume_id
    candidate_id = session.candidate_id
    db.delete(session)
    db.flush()
    remaining_sessions = db.query(InterviewSession).filter(
        InterviewSession.candidate_id == candidate_id
    ).count()
    candidate = db.get(Candidate, candidate_id)
    if candidate and remaining_sessions == 0:
        db.delete(candidate)
    db.commit()
    return {"deleted": True}


app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
