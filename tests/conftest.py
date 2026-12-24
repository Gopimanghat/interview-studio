import os
import sys
import tempfile
import uuid
from pathlib import Path

import httpx
import pytest


_test_database_directory = tempfile.TemporaryDirectory(prefix="interview-studio-tests-")
_test_database_path = _test_database_directory.name.replace("\\", "/")

os.environ["APP_ENV"] = "testing"
os.environ["DATABASE_URL"] = f"sqlite:///{_test_database_path}/app.db"
os.environ["DEMO_DATABASE_URL"] = f"sqlite:///{_test_database_path}/demo.db"
os.environ["GROQ_API_KEY"] = ""
os.environ["BEY_API_KEY"] = ""
os.environ["BEY_AGENT_ID"] = ""


@pytest.fixture(scope="session", autouse=True)
def migrate_temporary_test_databases():
    from alembic import command
    from alembic.config import Config

    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")


@pytest.fixture(autouse=True)
def prevent_real_provider_requests(monkeypatch):
    class UnexpectedExternalRequest:
        def __init__(self, *args, **kwargs):
            raise AssertionError("Tests must not make real external HTTP requests.")

    monkeypatch.setattr(httpx, "AsyncClient", UnexpectedExternalRequest)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.db.session import SessionLocal
    from app.models.auth import User

    email = f"test-{uuid.uuid4().hex}@example.test"
    password = "test-password-123"

    with TestClient(app) as test_client:
        preauth = test_client.get("/api/v1/auth/csrf")
        assert preauth.status_code == 200
        preauth_token = preauth.json()["csrf_token"]

        signup = test_client.post(
            "/api/v1/auth/signup",
            headers={"X-CSRF-Token": preauth_token},
            json={
                "full_name": "Interview Test User",
                "email": email,
                "password": password,
                "confirm_password": password,
            },
        )
        assert signup.status_code == 201, signup.text
        user_id = signup.json()["user"]["id"]

        authenticated_csrf = test_client.get("/api/v1/auth/csrf")
        assert authenticated_csrf.status_code == 200
        test_client.headers.update({
            "X-CSRF-Token": authenticated_csrf.json()["csrf_token"]
        })

        try:
            yield test_client
        finally:
            test_client.post("/api/v1/auth/logout")
            db = SessionLocal()
            try:
                user = db.get(User, user_id)
                if user:
                    db.delete(user)
                    db.commit()
            finally:
                db.close()


def pytest_sessionfinish(session, exitstatus):
    database_module = sys.modules.get("app.db.session")
    if database_module:
        database_module.engine.dispose()
        database_module.demo_engine.dispose()
    _test_database_directory.cleanup()