from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings, normalize_database_url
from app.db.base import Base
import app.models


config = context.config
target_metadata = Base.metadata


def _database_urls() -> list[str]:
    settings = get_settings()
    urls = (
        normalize_database_url(settings.database_url),
        normalize_database_url(settings.demo_database_url),
    )
    return list(dict.fromkeys(url for url in urls if url))


def run_migrations_offline() -> None:
    for url in _database_urls():
        context.configure(
            url=url,
            target_metadata=target_metadata,
            literal_binds=True,
            dialect_opts={"paramstyle": "named"},
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


def run_migrations_online() -> None:
    for url in _database_urls():
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        connectable = create_engine(
            url,
            connect_args=connect_args,
            poolclass=NullPool,
        )
        try:
            with connectable.connect() as connection:
                context.configure(
                    connection=connection,
                    target_metadata=target_metadata,
                    compare_type=True,
                    render_as_batch=connection.dialect.name == "sqlite",
                )
                with context.begin_transaction():
                    context.run_migrations()
        finally:
            connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()