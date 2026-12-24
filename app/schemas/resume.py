from typing import Any
from pydantic import BaseModel, Field


class ResumeProfile(BaseModel):
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    experience: list[dict[str, Any]] = Field(default_factory=list)
    projects: list[dict[str, Any]] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    topics_to_probe: list[str] = Field(default_factory=list)
    missing_or_unclear_information: list[str] = Field(default_factory=list)


class ResumeStatus(BaseModel):
    id: str
    candidate_id: str
    original_filename: str
    status: str
    profile: ResumeProfile | None = None
    warning: str | None = None
