from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.answer import InterviewAnswer


def answered_count(db: Session, session_id: str) -> int:
    return db.query(InterviewAnswer).filter(InterviewAnswer.session_id == session_id).count()


def require_answer_not_duplicate(db: Session, session_id: str, question_id: str) -> None:
    existing = db.query(InterviewAnswer).filter(
        InterviewAnswer.session_id == session_id,
        InterviewAnswer.question_id == question_id,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="This question has already been answered.")
