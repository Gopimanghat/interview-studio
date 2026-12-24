from pydantic import BaseModel, Field
from datetime import datetime


class InterviewCreate(BaseModel):
    candidate_id: str
    resume_id: str
    mode: str = Field(pattern="^(text|video)$")


class QuestionResponse(BaseModel):
    id: str
    question_number: int
    question_text: str
    category: str
    competency: str


class QuestionPlanItem(BaseModel):
    question_number: int = Field(ge=1)
    question_text: str = Field(min_length=8)
    category: str = Field(min_length=1)
    competency: str = Field(min_length=1)


class SessionResponse(BaseModel):
    id: str
    candidate_id: str
    resume_id: str
    mode: str
    status: str
    question_count: int
    current_question_index: int
    answered_count: int
    is_partial: bool = False


class AnswerCreate(BaseModel):
    question_id: str
    answer_text: str = Field(min_length=1, max_length=10000)


class InterviewHistoryItem(BaseModel):
    id: str
    candidate_name: str
    target_role: str
    mode: str
    status: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    answered_count: int
    question_count: int
    overall_score: float | None = None
