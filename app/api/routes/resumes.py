from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.auth import AccessContext, authorize_candidate, get_work_db, require_access, require_csrf
from app.models.candidate import Candidate
from app.models.answer import Resume
from app.core.security import new_id
from app.core.config import get_settings
from app.services.resume_parser import extract_resume_text
from app.services.resume_analyzer import ResumeAnalyzer
from app.schemas.resume import ResumeStatus

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("/upload", response_model=ResumeStatus, status_code=201)
async def upload_resume(
    candidate_id: str = Form(...),
    consent: bool = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_work_db),
    access: AccessContext = Depends(require_csrf),
):
    if not consent:
        raise HTTPException(status_code=400, detail="Resume processing consent is required.")
    candidate = db.get(Candidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    authorize_candidate(candidate, access)
    if not file.filename or not file.filename.lower().endswith((".pdf", ".docx")):
        raise HTTPException(status_code=400, detail="Unsupported resume type. Upload a PDF or DOCX file.")
    content = await file.read()
    limit = get_settings().max_resume_size_mb * 1024 * 1024
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="The resume file is empty.")
    if len(content) > limit:
        raise HTTPException(status_code=413, detail=f"Resume exceeds the {get_settings().max_resume_size_mb} MB limit.")
    try:
        text = extract_resume_text(file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail="The resume could not be read. Upload a clearer PDF or DOCX.") from exc
    if len(text.strip()) < 40:
        raise HTTPException(status_code=422, detail="Very little text was extracted. Upload a clearer, text-readable resume.")

    resume = Resume(
        id=new_id("resume"),
        candidate_id=candidate_id,
        original_filename=file.filename,
        extracted_text=text,
        status="analyzing",
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)
    try:
        profile = await ResumeAnalyzer().analyze(text, candidate.target_role)
        resume.structured_profile = profile.model_dump()
        resume.status = "ready"
        db.commit()
    except Exception as exc:
        resume.status = "failed"
        db.commit()
        raise HTTPException(status_code=502, detail=f"Resume analysis failed. Please retry. {exc}") from exc

    return ResumeStatus(
        id=resume.id,
        candidate_id=resume.candidate_id,
        original_filename=resume.original_filename,
        status=resume.status,
        profile=profile,
        warning="AI analysis is unavailable; a basic profile was used." if not get_settings().groq_api_key else None,
    )


@router.get("/{resume_id}", response_model=ResumeStatus)
def get_resume(resume_id: str, db: Session = Depends(get_work_db), access: AccessContext = Depends(require_access)):
    resume = db.get(Resume, resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    candidate = db.get(Candidate, resume.candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Resume not found")
    authorize_candidate(candidate, access)
    profile = resume.structured_profile
    warning = None
    if resume.status == "failed":
        warning = "Resume analysis failed. Retry the upload."
    return ResumeStatus(
        id=resume.id,
        candidate_id=resume.candidate_id,
        original_filename=resume.original_filename,
        status=resume.status,
        profile=profile,
        warning=warning,
    )
