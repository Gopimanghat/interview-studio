import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect


def test_migrated_schema_matches_current_models():
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.check(config)


def test_alembic_migrates_both_configured_databases():
    from app.db.session import demo_engine, engine

    expected_tables = {
        "users",
        "auth_sessions",
        "candidates",
        "resumes",
        "interview_sessions",
        "interview_questions",
        "interview_answers",
        "evaluations",
        "alembic_version",
    }
    for database_engine in (engine, demo_engine):
        inspector = inspect(database_engine)
        assert expected_tables.issubset(set(inspector.get_table_names()))
        assert {"user_id", "guest_session_id"}.issubset(
            {column["name"] for column in inspector.get_columns("candidates")}
        )
        assert "updated_at" in {
            column["name"]
            for column in inspector.get_columns("interview_sessions")
        }


def test_postgresql_urls_select_psycopg_driver():
    from app.core.config import normalize_database_url

    assert normalize_database_url("postgres://db.example/app") == (
        "postgresql+psycopg://db.example/app"
    )
    assert normalize_database_url("postgresql://db.example/app") == (
        "postgresql+psycopg://db.example/app"
    )


def test_upgrade_preserves_existing_sqlite_tables_and_rows(tmp_path, monkeypatch):
    existing_db = tmp_path / "existing.sqlite"
    demo_db = tmp_path / "demo.sqlite"
    with sqlite3.connect(existing_db) as connection:
        connection.execute(
            "CREATE TABLE candidates ("
            "id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, "
            "target_role VARCHAR NOT NULL, created_at DATETIME NOT NULL)"
        )
        connection.execute(
            "INSERT INTO candidates (id, name, target_role, created_at) "
            "VALUES (?, ?, ?, ?)",
            ("existing-candidate", "Ada", "Engineer", "2024-01-01 00:00:00"),
        )

    from app.core.config import get_settings

    existing_url = f"sqlite:///{existing_db.as_posix()}"
    demo_url = f"sqlite:///{demo_db.as_posix()}"
    try:
        with monkeypatch.context() as environment:
            environment.setenv("DATABASE_URL", existing_url)
            environment.setenv("DEMO_DATABASE_URL", demo_url)
            get_settings.cache_clear()
            config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
            command.upgrade(config, "head")
    finally:
        get_settings.cache_clear()

    with sqlite3.connect(existing_db) as connection:
        candidate = connection.execute(
            "SELECT name, target_role FROM candidates WHERE id = ?",
            ("existing-candidate",),
        ).fetchone()
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(candidates)")
        }
        session_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(interview_sessions)")
        }
        assert candidate == ("Ada", "Engineer")
        assert {"user_id", "guest_session_id"}.issubset(columns)
        assert "updated_at" in session_columns
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0002_account_history_fields"

    with sqlite3.connect(demo_db) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()[0] == "0002_account_history_fields"
