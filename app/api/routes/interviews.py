from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.auth import AccessContext, authorize_candidate, get_work_db, require_access, require_csrf
from app.core.security import new_id
from app.core.config import get_settings
from app.models.candidate import Candidate
from app.models.answer import Resume, InterviewAnswer, Evaluation
from app.models.interview import InterviewSession, InterviewQuestion
from app.schemas.interview import (
    InterviewCreate,
    SessionResponse,
    AnswerCreate,
    QuestionResponse,
    InterviewHistoryItem,
)
from app.schemas.resume import ResumeProfile
from app.services.question_generator import QuestionGenerator
from app.services.interview_service import answered_count, require_answer_not_duplicate
from app.services.evaluation_service import EvaluationService, calculate_question_score
from app.services.beyond_presence_service import BeyondPresenceService

router = APIRouter(prefix="/interviews", tags=["interviews"])


def _touch_session(db: Session, session: InterviewSession) -> None:
    session.updated_at = datetime.now(timezone.utc)


@router.get("/history", response_model=list[InterviewHistoryItem])
def interview_history(
    db: Session = Depends(get_work_db),
    access: AccessContext = Depends(require_access),
):
    if access.mode == "demo":
        return []
    sessions = (
        db.query(InterviewSession)
        .join(Candidate, Candidate.id == InterviewSession.candidate_id)
        .filter(Candidate.user_id == access.user_id)
        .order_by(InterviewSession.updated_at.desc(), InterviewSession.created_at.desc())
        .all()
    )
    items = []
    for session in sessions:
        candidate = db.get(Candidate, session.candidate_id)
        if not candidate:
            continue
        evaluations = db.query(Evaluation).filter(
            Evaluation.session_id == session.id,
            Evaluation.question_id.is_not(None),
        ).all()
        overall_score = None
        if evaluations:
            overall_score = round(sum(item.score for item in evaluations) / len(evaluations), 2)
        items.append(InterviewHistoryItem(
            id=session.id,
            candidate_name=candidate.name,
            target_role=candidate.target_role,
            mode=session.mode,
            status=session.status,
            created_at=session.created_at,
            updated_at=session.updated_at or session.created_at,
            completed_at=session.completed_at,
            answered_count=answered_count(db, session.id),
            question_count=session.question_count,
            overall_score=overall_score,
        ))
    return items


@router.get("/history/{session_id}")
def interview_history_detail(
    session_id: str,
    db: Session = Depends(get_work_db),
    access: AccessContext = Depends(require_access),
):
    session = db.get(InterviewSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_session(db, session, access)
    candidate = db.get(Candidate, session.candidate_id)
    resume = db.get(Resume, session.resume_id)
    questions = db.query(InterviewQuestion).filter(
        InterviewQuestion.session_id == session_id
    ).order_by(InterviewQuestion.question_number).all()
    answers = db.query(InterviewAnswer).filter(
        InterviewAnswer.session_id == session_id
    ).all()
    evaluations = db.query(Evaluation).filter(
        Evaluation.session_id == session_id
    ).all()
    answer_map = {answer.question_id: answer.answer_text for answer in answers}
    evaluation_map = {evaluation.question_id: evaluation for evaluation in evaluations}
    question_items = []
    for question in questions:
        evaluation = evaluation_map.get(question.id)
        question_items.append({
            "id": question.id,
            "question_number": question.question_number,
            "question_text": question.question_text,
            "category": question.category,
            "competency": question.competency,
            "answer": answer_map.get(question.id),
            "evaluation": {
                "score": evaluation.score,
                "category_scores": evaluation.category_scores,
                "strengths": evaluation.strengths,
                "improvements": evaluation.improvements,
                "feedback": evaluation.feedback,
            } if evaluation else None,
        })
    overall_score = None
    scored = [item["evaluation"]["score"] for item in question_items if item["evaluation"]]
    if scored:
        overall_score = round(sum(scored) / len(scored), 2)
    return {
        "session": {
            "id": session.id,
            "mode": session.mode,
            "status": session.status,
            "question_count": session.question_count,
            "current_question_index": session.current_question_index,
            "answered_count": len(answer_map),
            "created_at": session.created_at,
            "updated_at": session.updated_at or session.created_at,
            "completed_at": session.completed_at,
            "overall_score": overall_score,
        },
        "candidate": {
            "id": candidate.id,
            "name": candidate.name,
            "target_role": candidate.target_role,
        } if candidate else None,
        "resume": {
            "id": resume.id,
            "original_filename": resume.original_filename,
            "extracted_text": resume.extracted_text,
            "structured_profile": resume.structured_profile,
            "status": resume.status,
        } if resume else None,
        "questions": question_items,
    }


def authorize_session(db: Session, session: InterviewSession, access: AccessContext) -> None:
    candidate = db.get(Candidate, session.candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_candidate(candidate, access)


@router.get("/avatar-status")
async def avatar_status(access: AccessContext = Depends(require_access)):
    return await BeyondPresenceService().status()


@router.post("", response_model=SessionResponse, status_code=201)
async def create_interview(payload: InterviewCreate, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_csrf)):
    candidate = db.get(Candidate, payload.candidate_id)
    resume = db.get(Resume, payload.resume_id)
    if not candidate or not resume:
        raise HTTPException(status_code=404, detail="Candidate or resume not found")
    authorize_candidate(candidate, access)
    if resume.candidate_id != candidate.id:
        raise HTTPException(status_code=400, detail="The resume belongs to another candidate")
    if resume.status != "ready" or not resume.structured_profile:
        raise HTTPException(status_code=409, detail="Resume analysis is not ready")
    if payload.mode == "video":
        provider_status = await BeyondPresenceService().status()
        if not provider_status["available"]:
            raise HTTPException(status_code=409, detail=provider_status["message"])
    count = 0 if payload.mode == "video" else min(get_settings().max_interview_questions, 6)
    session = InterviewSession(
        id=new_id("session"),
        candidate_id=candidate.id,
        resume_id=resume.id,
        mode=payload.mode,
        status="created",
        question_count=count,
        current_question_index=0,
    )
    db.add(session)
    db.flush()
    if payload.mode == "text":
        profile = ResumeProfile.model_validate(resume.structured_profile)
        try:
            items = await QuestionGenerator().generate(candidate.target_role, profile, count)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Question generation failed. Please retry. {exc}") from exc
        for item in items:
            db.add(InterviewQuestion(
                id=new_id("question"),
                session_id=session.id,
                question_number=int(item["question_number"]),
                question_text=item["question_text"],
                category=item["category"],
                competency=item["competency"],
            ))
    db.commit()
    db.refresh(session)
    return build_session_response(db, session)


def build_session_response(db: Session, session: InterviewSession) -> SessionResponse:
    count = answered_count(db, session.id)
    return SessionResponse(
        id=session.id,
        candidate_id=session.candidate_id,
        resume_id=session.resume_id,
        mode=session.mode,
        status=session.status,
        question_count=session.question_count,
        current_question_index=session.current_question_index,
        answered_count=count,
        is_partial=session.status == "completed" and count < session.question_count,
    )


@router.get("/{session_id}", response_model=SessionResponse)
def get_session(session_id: str, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_access)):
    session = db.get(InterviewSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_session(db, session, access)
    return build_session_response(db, session)


@router.post("/{session_id}/start", response_model=SessionResponse)
def start_session(session_id: str, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_csrf)):
    session = db.get(InterviewSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_session(db, session, access)
    if session.status in ("completed", "failed"):
        raise HTTPException(status_code=409, detail="This interview session can no longer be started")
    session.status = "in_progress"
    _touch_session(db, session)
    db.commit()
    db.refresh(session)
    return build_session_response(db, session)


@router.get("/{session_id}/current-question", response_model=QuestionResponse)
def current_question(session_id: str, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_access)):
    session = db.get(InterviewSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_session(db, session, access)
    question = db.query(InterviewQuestion).filter(
        InterviewQuestion.session_id == session_id,
        InterviewQuestion.question_number == session.current_question_index + 1,
    ).first()
    if not question:
        raise HTTPException(status_code=404, detail="No current question")
    return question


@router.post("/{session_id}/answers", response_model=SessionResponse)
def submit_answer(session_id: str, payload: AnswerCreate, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_csrf)):
    session = db.get(InterviewSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_session(db, session, access)
    if session.status not in ("in_progress", "created"):
        raise HTTPException(status_code=409, detail="This interview is not accepting answers")
    question = db.get(InterviewQuestion, payload.question_id)
    if not question or question.session_id != session_id:
        raise HTTPException(status_code=404, detail="Question not found for this interview")
    if question.question_number != session.current_question_index + 1:
        raise HTTPException(status_code=409, detail="This question is not the current question")
    require_answer_not_duplicate(db, session_id, payload.question_id)
    db.add(InterviewAnswer(
        id=new_id("answer"),
        session_id=session_id,
        question_id=payload.question_id,
        answer_text=payload.answer_text.strip(),
    ))
    if session.status == "created":
        session.status = "in_progress"
    session.current_question_index = min(session.question_count, session.current_question_index + 1)
    _touch_session(db, session)
    db.commit()
    db.refresh(session)
    return build_session_response(db, session)


@router.post("/{session_id}/complete", response_model=SessionResponse)
async def complete_session(session_id: str, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_csrf)):
    session = db.get(InterviewSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_session(db, session, access)
    if session.mode == "video":
        if session.status != "completed":
            session.status = "completed"
            session.completed_at = datetime.now(timezone.utc)
            _touch_session(db, session)
            db.commit()
        db.refresh(session)
        return build_session_response(db, session)
    session.status = "evaluating"
    _touch_session(db, session)
    db.commit()
    try:
        answers = db.query(InterviewAnswer).filter(InterviewAnswer.session_id == session_id).all()
        for answer in answers:
            existing = db.query(Evaluation).filter(
                Evaluation.session_id == session_id,
                Evaluation.question_id == answer.question_id,
            ).first()
            if existing:
                continue
            question = db.get(InterviewQuestion, answer.question_id)
            result = await EvaluationService().evaluate(
                question.question_text if question else "",
                question.category if question else "General",
                answer.answer_text,
            )
            score = calculate_question_score(result["category_scores"])
            db.add(Evaluation(
                id=new_id("evaluation"),
                session_id=session_id,
                question_id=answer.question_id,
                category_scores=result["category_scores"],
                score=score,
                strengths=result["strengths"],
                improvements=result["improvements"],
                feedback=result["feedback"],
                rubric_version=session.rubric_version,
            ))
        db.commit()
        session.status = "completed"
        session.completed_at = datetime.now(timezone.utc)
        _touch_session(db, session)
        db.commit()
    except Exception as exc:
        session.status = "failed"
        db.commit()
        raise HTTPException(status_code=502, detail=f"Evaluation failed. Answers are saved; retry completion. {exc}") from exc
    db.refresh(session)
    return build_session_response(db, session)


@router.post("/{session_id}/avatar-session")
async def avatar_session(session_id: str, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_csrf)):
    session = db.get(InterviewSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    authorize_session(db, session, access)
    if session.mode != "video":
        raise HTTPException(status_code=409, detail="This interview is not in video mode")
    return await BeyondPresenceService().embed_config()
