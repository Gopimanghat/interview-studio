from sqlalchemy import text

from app.db.session import DemoSessionLocal


def cleanup_demo_session(demo_session_id: str) -> None:
    db = DemoSessionLocal()
    try:
        db.execute(
            text("""
                DELETE FROM evaluations
                WHERE session_id IN (
                    SELECT s.id FROM interview_sessions s
                    JOIN candidates c ON c.id = s.candidate_id
                    WHERE c.guest_session_id = :guest_id
                )
            """),
            {"guest_id": demo_session_id},
        )
        db.execute(
            text("""
                DELETE FROM interview_answers
                WHERE session_id IN (
                    SELECT s.id FROM interview_sessions s
                    JOIN candidates c ON c.id = s.candidate_id
                    WHERE c.guest_session_id = :guest_id
                )
            """),
            {"guest_id": demo_session_id},
        )
        db.execute(
            text("""
                DELETE FROM interview_questions
                WHERE session_id IN (
                    SELECT s.id FROM interview_sessions s
                    JOIN candidates c ON c.id = s.candidate_id
                    WHERE c.guest_session_id = :guest_id
                )
            """),
            {"guest_id": demo_session_id},
        )
        db.execute(
            text("""
                DELETE FROM interview_sessions
                WHERE candidate_id IN (
                    SELECT id FROM candidates WHERE guest_session_id = :guest_id
                )
            """),
            {"guest_id": demo_session_id},
        )
        db.execute(
            text("""
                DELETE FROM resumes
                WHERE candidate_id IN (
                    SELECT id FROM candidates WHERE guest_session_id = :guest_id
                )
            """),
            {"guest_id": demo_session_id},
        )
        db.execute(
            text("DELETE FROM candidates WHERE guest_session_id = :guest_id"),
            {"guest_id": demo_session_id},
        )
        db.commit()
    finally:
        db.close()
