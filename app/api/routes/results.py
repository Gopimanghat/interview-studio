from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.auth import AccessContext, authorize_candidate, get_work_db, require_access
from app.models.candidate import Candidate
from app.models.answer import Evaluation
from app.models.interview import InterviewSession, InterviewQuestion
from app.schemas.evaluation import EvaluationResponse

router = APIRouter(prefix="/interviews", tags=["results"])


@router.get("/{session_id}/results", response_model=EvaluationResponse)
def get_results(session_id: str, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_access)):
    session = db.get(InterviewSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    candidate = db.get(Candidate, session.candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_candidate(candidate, access)
    if session.status != "completed":
        raise HTTPException(status_code=409, detail="Interview evaluation is not complete")
    if session.mode == "video":
        raise HTTPException(status_code=409, detail="Results are not available in the free version.")
    evaluations = db.query(Evaluation).filter(
        Evaluation.session_id == session_id,
        Evaluation.question_id.is_not(None),
    ).all()
    if not evaluations:
        return EvaluationResponse(
            overall_score=0,
            categories={name: 0 for name in ("relevance", "accuracy", "clarity", "depth", "evidence")},
            strengths=["You started an interview practice session."],
            improvements=["Submit at least one answer before ending to receive detailed feedback."],
            question_feedback=[],
            suggested_topics=["Core role knowledge", "Answer structure", "Resume examples"],
            is_partial=True,
        )
    category_names = ("relevance", "accuracy", "clarity", "depth", "evidence")
    categories = {
        name: round(sum(e.category_scores[name] for e in evaluations) / len(evaluations), 2)
        for name in category_names
    }
    overall = sum(e.score for e in evaluations) / len(evaluations)
    strengths = []
    improvements = []
    question_feedback = []
    for evaluation in evaluations:
        for item in evaluation.strengths:
            if item not in strengths:
                strengths.append(item)
        for item in evaluation.improvements:
            if item not in improvements:
                improvements.append(item)
        question = db.get(InterviewQuestion, evaluation.question_id)
        question_feedback.append({
            "question_number": question.question_number if question else None,
            "question": question.question_text if question else "",
            "score": round(evaluation.score, 2),
            "category_scores": evaluation.category_scores,
            "feedback": evaluation.feedback,
        })
    weak_category = min(categories, key=categories.get)
    suggested_topics = [
        f"Practice {weak_category} in role-specific examples",
        "Structure answers using situation, action, and result",
        "Review the core concepts for your target role",
    ]
    return EvaluationResponse(
        overall_score=round(overall, 2),
        categories=categories,
        strengths=strengths[:5] or ["You completed the interview practice."],
        improvements=improvements[:5] or ["Continue practicing concise, evidence-based answers."],
        question_feedback=question_feedback,
        suggested_topics=suggested_topics,
        is_partial=len(evaluations) < session.question_count,
    )
