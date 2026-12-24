from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings, normalize_database_url


settings = get_settings()
database_url = normalize_database_url(settings.database_url)
connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
engine = create_engine(
    database_url,
    connect_args=connect_args,
    pool_pre_ping=database_url.startswith("postgresql"),
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

demo_database_url = normalize_database_url(settings.demo_database_url)
demo_connect_args = {"check_same_thread": False} if demo_database_url.startswith("sqlite") else {}
demo_engine = create_engine(
    demo_database_url,
    connect_args=demo_connect_args,
    pool_pre_ping=demo_database_url.startswith("postgresql"),
)
DemoSessionLocal = sessionmaker(bind=demo_engine, autoflush=False, autocommit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_demo_db():
    db = DemoSessionLocal()
    try:
        yield db
    finally:
        db.close()
