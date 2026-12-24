from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.auth import AccessContext, authorize_candidate, get_work_db, require_access, require_csrf
from app.models.candidate import Candidate
from app.schemas.candidate import (
    CandidateCreate,
    CandidateDraftCreate,
    CandidateResponse,
    CandidateRoleUpdate,
)
from app.core.security import new_id

router = APIRouter(prefix="/candidates", tags=["candidates"])


@router.post("/draft", response_model=CandidateResponse, status_code=201)
def create_candidate_draft(payload: CandidateDraftCreate, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_csrf)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Name cannot be blank")
    candidate = Candidate(
        id=new_id("candidate"),
        name=name,
        target_role="",
        user_id=None if access.mode == "demo" else access.user_id,
        guest_session_id=access.demo_session_id if access.mode == "demo" else None,
    )
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return candidate


@router.post("", response_model=CandidateResponse, status_code=201)
def create_candidate(payload: CandidateCreate, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_csrf)):
    if not payload.name.strip() or not payload.target_role.strip():
        raise HTTPException(status_code=422, detail="Name and target role cannot be blank")
    candidate = Candidate(
        id=new_id("candidate"),
        name=payload.name.strip(),
        target_role=payload.target_role.strip(),
        user_id=None if access.mode == "demo" else access.user_id,
        guest_session_id=access.demo_session_id if access.mode == "demo" else None,
    )
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return candidate


@router.patch("/{candidate_id}", response_model=CandidateResponse)
def update_candidate_role(
    candidate_id: str,
    payload: CandidateRoleUpdate,
    db: Session = Depends(get_work_db),
    access: AccessContext = Depends(require_csrf),
):
    candidate = db.get(Candidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    authorize_candidate(candidate, access)
    if candidate.target_role.strip() or candidate.resumes or candidate.sessions:
        raise HTTPException(status_code=409, detail="Candidate onboarding is already complete")
    target_role = payload.target_role.strip()
    if not target_role:
        raise HTTPException(status_code=422, detail="Target role cannot be blank")
    candidate.target_role = target_role
    db.commit()
    db.refresh(candidate)
    return candidate


@router.get("/{candidate_id}", response_model=CandidateResponse)
def get_candidate(candidate_id: str, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_access)):
    candidate = db.get(Candidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    authorize_candidate(candidate, access)
    return candidate
