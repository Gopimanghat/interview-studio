from pydantic import BaseModel


class EvaluationResponse(BaseModel):
    overall_score: float
    score_label: str = "Practice score"
    categories: dict[str, float]
    strengths: list[str]
    improvements: list[str]
    question_feedback: list[dict]
    suggested_topics: list[str]
    is_partial: bool
    disclaimer: str = "AI-generated practice feedback; not a hiring prediction."
