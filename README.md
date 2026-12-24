# AI Interview Practice Platform

A FastAPI and JavaScript MVP for resume-aware interview practice. It supports the complete text interview journey, deterministic fallback responses without API keys, Groq integration for AI analysis, and a Beyond Presence adapter for video when configured. Video interviews do not save transcript answers; their result page displays that results are unavailable in the free version.

## Conversational onboarding

The web app guides candidates through their name, target role, resume upload, and interview-mode choice one step at a time. Candidate details, extracted resume content, interview mode, questions, answers, and evaluations remain in the existing SQLite database. Browser session storage keeps only database record IDs and the already-saved interview mode so the current browser tab can restore its place in the flow.

The onboarding uses `POST /api/v1/candidates/draft` to save a name and `PATCH /api/v1/candidates/{candidate_id}` to save the target role on that same candidate record. Resume processing and interview creation continue to use the existing API routes.

## Run locally

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>. Swagger documentation is at <http://127.0.0.1:8000/docs>.

## Database migrations

The app does not create or alter tables at startup. Apply Alembic migrations to both `DATABASE_URL` and `DEMO_DATABASE_URL` before starting the server:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

Alembic reads both URLs from the environment or `.env`. Existing SQLite databases are upgraded in place; migrations preserve existing tables and rows. Keep a backup before applying schema changes.

The separate product landing page is available at <http://127.0.0.1:8000/landing/>. Its dashboard links continue to open the existing interview application at the root URL.

## Configuration

Set `GROQ_API_KEY` to enable Groq resume analysis, question generation, and evaluation. If it is absent, the app uses deterministic demo fallbacks.

Set `BEY_API_KEY` and `BEY_AGENT_ID` for a Beyond Presence Managed Agent. The backend verifies the key and agent with the documented API, then embeds the managed conversation at `https://bey.chat/{agent-id}`. The API key remains server-side. The managed agent should be configured in Beyond Presence Studio to act as an interview practice coach. Text remains available as a fallback.

## Privacy and deletion

The MVP stores extracted resume text and interview data in SQLite locally and does not retain uploaded originals. Delete a session from the results screen or with `DELETE /api/v1/sessions/{session_id}`.

## Test

```powershell
pytest -q
```
