from functools import lru_cache
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_secret_key: str = "replace-this-for-local-development"
    database_url: str = "sqlite:///./interview_app.db"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    bey_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("BEY_API_KEY", "BEYOND_PRESENCE_API_KEY"),
    )
    bey_agent_id: str = Field(
        default="",
        validation_alias=AliasChoices("BEY_AGENT_ID", "BEYOND_PRESENCE_AGENT_ID"),
    )
    max_resume_size_mb: int = 5
    max_interview_questions: int = 6
    session_ttl_hours: int = 24
    demo_ttl_minutes: int = 60
    demo_database_url: str = "sqlite:///./interview_demo.db"
    login_attempt_limit: int = 5
    login_attempt_window_minutes: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
