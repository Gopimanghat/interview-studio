from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings


settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

demo_connect_args = {"check_same_thread": False} if settings.demo_database_url.startswith("sqlite") else {}
demo_engine = create_engine(settings.demo_database_url, connect_args=demo_connect_args)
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
