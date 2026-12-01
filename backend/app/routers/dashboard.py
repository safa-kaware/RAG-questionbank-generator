"""Dashboard statistics and the activity feed."""

from fastapi import APIRouter, Query

from app.database import get_db

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def dashboard():
    with get_db() as conn:
        docs = conn.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(status = 'ready'), 0) AS ready "
            "FROM documents"
        ).fetchone()
        questions = conn.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(is_saved), 0) AS saved FROM questions"
        ).fetchone()
        attempts = conn.execute(
            "SELECT COUNT(*) AS total, AVG(percentage) AS average FROM quiz_attempts "
            "WHERE status = 'completed'"
        ).fetchone()
        quizzes = conn.execute("SELECT COUNT(*) AS total FROM quizzes").fetchone()
        cards = conn.execute(
            "SELECT COUNT(*) AS total, "
            "COALESCE(SUM(status = 'understood'), 0) AS understood, "
            "COALESCE(SUM(status = 'revision'), 0) AS revision FROM flashcards"
        ).fetchone()
        conversations = conn.execute("SELECT COUNT(*) AS total FROM conversations").fetchone()
        recent_documents = conn.execute(
            "SELECT id, original_name, file_type, status, chunk_count, page_count, created_at "
            "FROM documents ORDER BY created_at DESC, id DESC LIMIT 5"
        ).fetchall()
        recent_activity = conn.execute(
            "SELECT * FROM activity ORDER BY id DESC LIMIT 8"
        ).fetchall()
        recent_attempts = conn.execute(
            "SELECT a.id, a.score, a.total, a.percentage, a.completed_at, q.title AS quiz_title "
            "FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id "
            "WHERE a.status = 'completed' ORDER BY a.id DESC LIMIT 5"
        ).fetchall()

    average = attempts["average"]
    return {
        "documents": {"total": docs["total"], "ready": docs["ready"]},
        "questions": {"total": questions["total"], "saved": questions["saved"]},
        "quizzes": {"total": quizzes["total"]},
        "attempts": {
            "total": attempts["total"],
            "average_score": round(average, 1) if average is not None else None,
        },
        "flashcards": {
            "total": cards["total"],
            "understood": cards["understood"],
            "revision": cards["revision"],
        },
        "conversations": {"total": conversations["total"]},
        "recent_documents": [dict(r) for r in recent_documents],
        "recent_activity": [dict(r) for r in recent_activity],
        "recent_attempts": [dict(r) for r in recent_attempts],
    }


@router.get("/activity")
def activity(limit: int = Query(default=50, ge=1, le=200)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return {"activity": [dict(r) for r in rows]}