from fastapi.testclient import TestClient
from app.main import app
from app.db.session import SessionLocal
from app.models.candidate import Candidate

client = TestClient(app)


def test_candidate_creation_and_validation():
    response = client.post("/api/v1/candidates", json={"name": "Ada", "target_role": "Software Engineer"})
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


def test_candidate_onboarding_saves_name_then_role():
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


def test_unknown_session():
    response = client.get("/api/v1/interviews/not-a-session")
    assert response.status_code == 404


def test_avatar_status_is_safe_when_unconfigured(monkeypatch):
    async def unavailable(self):
        return {"available": False, "message": "Video is not configured"}

    monkeypatch.setattr(
        "app.api.routes.interviews.BeyondPresenceService.status",
        unavailable,
    )
    response = client.get("/api/v1/interviews/avatar-status")
    assert response.status_code == 200
    assert response.json()["available"] is False
