"""Topic-level performance analytics built from stored quiz responses."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.database import get_db, log_activity

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

WEAK_BELOW = 60.0
STRONG_FROM = 80.0


def _level(accuracy: float) -> str:
    if accuracy < WEAK_BELOW:
        return "weak"
    if accuracy >= STRONG_FROM:
        return "strong"
    return "developing"


def _topic_stats(conn) -> list[dict]:
    """Accuracy per topic across all completed quiz attempts (weakest first)."""
    rows = conn.execute(
        "SELECT q.topic AS topic, COUNT(*) AS answered, "
        "COALESCE(SUM(r.is_correct), 0) AS correct, "
        "COUNT(DISTINCT q.id) AS questions, "
        "MAX(a.completed_at) AS last_practiced "
        "FROM quiz_responses r "
        "JOIN quiz_attempts a ON a.id = r.attempt_id "
        "JOIN questions q ON q.id = r.question_id "
        "WHERE a.status = 'completed' "
        "GROUP BY q.topic"
    ).fetchall()

    stats: list[dict] = []
    for row in rows:
        answered = row["answered"]
        correct = row["correct"]
        accuracy = round(correct / answered * 100, 1) if answered else 0.0
        stats.append(
            {
                "topic": row["topic"] or "General",
                "answered": answered,
                "correct": correct,
                "wrong": answered - correct,
                "questions": row["questions"],
                "accuracy": accuracy,
                "level": _level(accuracy),
                "last_practiced": row["last_practiced"],
            }
        )
    stats.sort(key=lambda s: (s["accuracy"], -s["answered"]))
    return stats


@router.get("/topics")
def topic_performance():
    with get_db() as conn:
        stats = _topic_stats(conn)

    answered = sum(s["answered"] for s in stats)
    correct = sum(s["correct"] for s in stats)
    return {
        "topics": stats,
        "summary": {
            "answered": answered,
            "correct": correct,
            "overall_accuracy": round(correct / answered * 100, 1) if answered else None,
            "weak_count": sum(1 for s in stats if s["level"] == "weak"),
            "needs_practice": sum(1 for s in stats if s["level"] != "strong"),
            "weakest_topic": stats[0]["topic"] if stats else None,
            "strongest_topic": stats[-1]["topic"] if stats else None,
        },
    }


class WeakPracticeRequest(BaseModel):
    topic: str | None = Field(default=None, max_length=200)
    limit: int = Field(default=10, ge=1, le=30)


@router.post("/weak-practice")
def weak_practice(body: WeakPracticeRequest):
    """Create a quiz from saved MCQ/True-False questions in weak topics."""
    with get_db() as conn:
        stats = _topic_stats(conn)
        if not stats:
            raise HTTPException(
                status_code=400,
                detail="Take at least one quiz first, so there is performance data to analyse.",
            )

        if body.topic:
            if not any(s["topic"] == body.topic for s in stats):
                raise HTTPException(status_code=404, detail="No quiz data for that topic yet.")
            targets = [body.topic]
        else:
            targets = [s["topic"] for s in stats if s["level"] != "strong"]
            if not targets:
                raise HTTPException(
                    status_code=400,
                    detail="Great news: all your topics are strong (80%+). Nothing to practise right now.",
                )

        marks = ",".join("?" for _ in targets)
        rows = conn.execute(
            "SELECT q.id, EXISTS(SELECT 1 FROM quiz_responses r "
            "WHERE r.question_id = q.id AND r.is_correct = 0) AS missed "
            "FROM questions q WHERE q.is_saved = 1 "
            "AND q.question_type IN ('mcq', 'true_false') "
            f"AND q.topic IN ({marks}) "
            "ORDER BY missed DESC, RANDOM() LIMIT ?",
            [*targets, body.limit],
        ).fetchall()

        if not rows:
            raise HTTPException(
                status_code=400,
                detail=(
                    "No saved MCQ or True/False questions exist for these topics yet. "
                    "Generate and save more questions for them in the Question Bank."
                ),
            )

        ids = [r["id"] for r in rows]
        title = f"Practice: {body.topic}" if body.topic else "Weak-topic practice"
        quiz_id = conn.execute("INSERT INTO quizzes (title) VALUES (?)", (title,)).lastrowid
        for position, question_id in enumerate(ids):
            conn.execute(
                "INSERT INTO quiz_questions (quiz_id, question_id, position) VALUES (?, ?, ?)",
                (quiz_id, question_id, position),
            )
        log_activity(conn, "quiz_created", f"Created '{title}' ({len(ids)} questions)")

    return {"id": quiz_id, "title": title, "question_count": len(ids), "topics": targets}