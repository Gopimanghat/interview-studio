import uuid

from app.db.session import SessionLocal
from app.models.candidate import Candidate
from app.models.answer import Resume


def test_candidate_creation_and_validation(client):
    response = client.post(
        "/api/v1/candidates",
        json={"name": "Ada", "target_role": "Software Engineer"},
    )
    assert response.status_code == 201
    candidate_id = response.json()["id"]
    try:
        assert response.json()["name"] == "Ada"

        invalid = client.post("/api/v1/candidates", json={"name": " ", "target_role": ""})
        assert invalid.status_code == 422
    finally:
        db = SessionLocal()
        try:
            candidate = db.get(Candidate, candidate_id)
            if candidate:
                db.delete(candidate)
                db.commit()
        finally:
            db.close()


def test_candidate_onboarding_saves_name_then_role(client):
    draft = client.post("/api/v1/candidates/draft", json={"name": "  Ada Lovelace  "})
    assert draft.status_code == 201
    candidate = draft.json()
    try:
        assert candidate["name"] == "Ada Lovelace"
        assert candidate["target_role"] == ""

        updated = client.patch(
            f"/api/v1/candidates/{candidate['id']}",
            json={"target_role": "  Software Engineer  "},
        )
        assert updated.status_code == 200
        assert updated.json()["id"] == candidate["id"]
        assert updated.json()["target_role"] == "Software Engineer"

        duplicate_update = client.patch(
            f"/api/v1/candidates/{candidate['id']}",
            json={"target_role": "Product Manager"},
        )
        assert duplicate_update.status_code == 409
    finally:
        db = SessionLocal()
        try:
            created_candidate = db.get(Candidate, candidate["id"])
            if created_candidate:
                db.delete(created_candidate)
                db.commit()
        finally:
            db.close()


def test_unknown_session(client):
    response = client.get("/api/v1/interviews/not-a-session")
    assert response.status_code == 404


def test_avatar_status_is_safe_when_unconfigured(client, monkeypatch):
    async def unavailable(self):
        return {"available": False, "message": "Video is not configured"}

    monkeypatch.setattr(
        "app.api.routes.interviews.BeyondPresenceService.status",
        unavailable,
    )
    response = client.get("/api/v1/interviews/avatar-status")
    assert response.status_code == 200
    assert response.json()["available"] is False


def test_video_interview_skips_text_generation_and_evaluation(client, monkeypatch):
    async def available(self):
        return {"available": True, "message": "Video is ready"}

    async def unexpected_provider_call(*args, **kwargs):
        raise AssertionError("Video interviews must not generate or evaluate text answers.")

    monkeypatch.setattr("app.api.routes.interviews.BeyondPresenceService.status", available)
    monkeypatch.setattr("app.api.routes.interviews.QuestionGenerator.generate", unexpected_provider_call)
    monkeypatch.setattr("app.api.routes.interviews.EvaluationService.evaluate", unexpected_provider_call)

    candidate_response = client.post("/api/v1/candidates/draft", json={"name": "Video Candidate"})
    assert candidate_response.status_code == 201
    candidate_id = candidate_response.json()["id"]
    role_response = client.patch(
        f"/api/v1/candidates/{candidate_id}",
        json={"target_role": "Software Engineer"},
    )
    assert role_response.status_code == 200

    resume_id = f"video-resume-{uuid.uuid4().hex}"
    db = SessionLocal()
    try:
        db.add(Resume(
            id=resume_id,
            candidate_id=candidate_id,
            original_filename="resume.txt",
            extracted_text="Software engineering experience",
            structured_profile={"headline": "Software Engineer"},
            status="ready",
        ))
        db.commit()
    finally:
        db.close()

    session_id = None
    try:
        response = client.post(
            "/api/v1/interviews",
            json={"candidate_id": candidate_id, "resume_id": resume_id, "mode": "video"},
        )
        assert response.status_code == 201, response.text
        session = response.json()
        session_id = session["id"]
        assert session["question_count"] == 0

        started = client.post(f"/api/v1/interviews/{session_id}/start")
        assert started.status_code == 200

        completed = client.post(f"/api/v1/interviews/{session_id}/complete")
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"
        assert completed.json()["answered_count"] == 0

        results = client.get(f"/api/v1/interviews/{session_id}/results")
        assert results.status_code == 409
        assert results.json()["detail"] == "Results are not available in the free version."
    finally:
        if session_id:
            client.delete(f"/api/v1/sessions/{session_id}")
        else:
            db = SessionLocal()
            try:
                candidate = db.get(Candidate, candidate_id)
                if candidate:
                    db.delete(candidate)
                    db.commit()
            finally:
                db.close()
