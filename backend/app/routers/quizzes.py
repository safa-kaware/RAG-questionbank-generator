"""Quizzes built from saved questions, scoring, and attempt history."""

import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.database import get_db, log_activity
from app.schemas import Difficulty
from app.services.question_store import attach_options, get_by_ids

router = APIRouter(prefix="/api", tags=["quizzes"])

GRADABLE = ("mcq", "true_false")


class QuizCreate(BaseModel):
    title: str = Field(default="", max_length=120)
    question_ids: list[int] | None = None
    document_id: int | None = None
    topic: str | None = None
    difficulty: Difficulty | None = None
    limit: int = Field(default=10, ge=1, le=50)


class AnswerIn(BaseModel):
    question_id: int
    selected_label: str | None = None
    marked_for_review: bool = False


class SubmitRequest(BaseModel):
    answers: list[AnswerIn] = Field(default_factory=list)


def _get_quiz_or_404(conn: sqlite3.Connection, quiz_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    return row


def _quiz_questions(conn: sqlite3.Connection, quiz_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT q.* FROM questions q JOIN quiz_questions qq ON qq.question_id = q.id "
        "WHERE qq.quiz_id = ? ORDER BY qq.position, q.id",
        (quiz_id,),
    ).fetchall()
    return attach_options(conn, rows)


def _attempt_review(conn: sqlite3.Connection, attempt_id: int) -> dict:
    attempt = conn.execute(
        "SELECT a.*, qz.title AS quiz_title FROM quiz_attempts a "
        "JOIN quizzes qz ON qz.id = a.quiz_id WHERE a.id = ?",
        (attempt_id,),
    ).fetchone()
    if attempt is None:
        raise HTTPException(status_code=404, detail="Attempt not found.")

    responses = conn.execute(
        "SELECT * FROM quiz_responses WHERE attempt_id = ? ORDER BY id", (attempt_id,)
    ).fetchall()
    questions = {q["id"]: q for q in get_by_ids(conn, [r["question_id"] for r in responses])}

    items = []
    for resp in responses:
        question = questions.get(resp["question_id"])
        if question is None:
            continue
        items.append(
            {
                "question_id": question["id"],
                "question_text": question["question_text"],
                "question_type": question["question_type"],
                "topic": question["topic"],
                "difficulty": question["difficulty"],
                "source_ref": question["source_ref"],
                "explanation": question["explanation"],
                "options": question["options"],
                "selected_label": resp["selected_label"],
                "is_correct": bool(resp["is_correct"]),
                "marked_for_review": bool(resp["marked_for_review"]),
            }
        )
    result = dict(attempt)
    result["items"] = items
    return result


@router.post("/quizzes")
def create_quiz(body: QuizCreate):
    with get_db() as conn:
        if body.question_ids:
            wanted = list(dict.fromkeys(body.question_ids))
            marks = ",".join("?" for _ in wanted)
            rows = conn.execute(
                f"SELECT id FROM questions WHERE id IN ({marks}) "
                "AND question_type IN ('mcq', 'true_false')",
                wanted,
            ).fetchall()
            valid = {r["id"] for r in rows}
            ordered = [i for i in wanted if i in valid]
            skipped = len(wanted) - len(ordered)
        else:
            where = ["is_saved = 1", "question_type IN ('mcq', 'true_false')"]
            params: list = []
            if body.document_id is not None:
                where.append("document_id = ?")
                params.append(body.document_id)
            if body.topic:
                where.append("topic = ?")
                params.append(body.topic)
            if body.difficulty:
                where.append("difficulty = ?")
                params.append(body.difficulty)
            params.append(body.limit)
            rows = conn.execute(
                "SELECT id FROM questions WHERE " + " AND ".join(where)
                + " ORDER BY RANDOM() LIMIT ?",
                params,
            ).fetchall()
            ordered = [r["id"] for r in rows]
            skipped = 0

        if not ordered:
            raise HTTPException(
                status_code=400,
                detail="No saved MCQ or True/False questions match. Generate and save some first.",
            )

        title = body.title.strip() or f"Quiz ({len(ordered)} questions)"
        quiz_id = conn.execute("INSERT INTO quizzes (title) VALUES (?)", (title,)).lastrowid
        for position, question_id in enumerate(ordered):
            conn.execute(
                "INSERT INTO quiz_questions (quiz_id, question_id, position) VALUES (?, ?, ?)",
                (quiz_id, question_id, position),
            )
        log_activity(conn, "quiz_created", f"Created quiz '{title}'")
    return {
        "id": quiz_id,
        "title": title,
        "question_count": len(ordered),
        "skipped_unsupported": skipped,
    }


@router.get("/quizzes")
def list_quizzes():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT q.*, "
            "(SELECT COUNT(*) FROM quiz_questions qq WHERE qq.quiz_id = q.id) AS question_count, "
            "(SELECT COUNT(*) FROM quiz_attempts a WHERE a.quiz_id = q.id AND a.status = 'completed') AS attempt_count, "
            "(SELECT MAX(a.percentage) FROM quiz_attempts a WHERE a.quiz_id = q.id AND a.status = 'completed') AS best_percentage, "
            "(SELECT a.percentage FROM quiz_attempts a WHERE a.quiz_id = q.id AND a.status = 'completed' ORDER BY a.id DESC LIMIT 1) AS last_percentage "
            "FROM quizzes q ORDER BY q.id DESC"
        ).fetchall()
    return {"quizzes": [dict(r) for r in rows]}


@router.get("/quizzes/{quiz_id}")
def get_quiz(quiz_id: int):
    """Quiz for taking: answers and explanations are NOT included."""
    with get_db() as conn:
        quiz = _get_quiz_or_404(conn, quiz_id)
        questions = _quiz_questions(conn, quiz_id)
    return {
        "id": quiz["id"],
        "title": quiz["title"],
        "created_at": quiz["created_at"],
        "questions": [
            {
                "id": q["id"],
                "question_text": q["question_text"],
                "question_type": q["question_type"],
                "difficulty": q["difficulty"],
                "topic": q["topic"],
                "options": [{"label": o["label"], "text": o["text"]} for o in q["options"]],
            }
            for q in questions
        ],
    }


@router.delete("/quizzes/{quiz_id}")
def delete_quiz(quiz_id: int):
    with get_db() as conn:
        _get_quiz_or_404(conn, quiz_id)
        conn.execute("DELETE FROM quizzes WHERE id = ?", (quiz_id,))
    return {"deleted": quiz_id}


@router.post("/quizzes/{quiz_id}/submit")
def submit_quiz(quiz_id: int, body: SubmitRequest):
    with get_db() as conn:
        quiz = _get_quiz_or_404(conn, quiz_id)
        questions = _quiz_questions(conn, quiz_id)
        if not questions:
            raise HTTPException(status_code=400, detail="This quiz has no questions left.")

        answers = {a.question_id: a for a in body.answers}
        graded = []
        score = 0
        for question in questions:
            answer = answers.get(question["id"])
            labels = {o["label"] for o in question["options"]}
            selected = answer.selected_label if answer else None
            if selected not in labels:
                selected = None
            correct_label = next(
                (o["label"] for o in question["options"] if o["is_correct"]), None
            )
            is_correct = selected is not None and selected == correct_label
            score += 1 if is_correct else 0
            graded.append(
                (
                    question["id"],
                    selected,
                    1 if is_correct else 0,
                    1 if (answer and answer.marked_for_review) else 0,
                )
            )

        total = len(questions)
        percentage = round(score / total * 100, 1)
        attempt_id = conn.execute(
            "INSERT INTO quiz_attempts (quiz_id, score, total, percentage, status, "
            "completed_at) VALUES (?, ?, ?, ?, 'completed', datetime('now'))",
            (quiz_id, score, total, percentage),
        ).lastrowid
        for question_id, selected, is_correct, marked in graded:
            conn.execute(
                "INSERT INTO quiz_responses (attempt_id, question_id, selected_label, "
                "is_correct, marked_for_review) VALUES (?, ?, ?, ?, ?)",
                (attempt_id, question_id, selected, is_correct, marked),
            )
        log_activity(
            conn,
            "quiz_completed",
            f"Scored {score}/{total} ({percentage}%) on '{quiz['title']}'",
        )
        return _attempt_review(conn, attempt_id)


@router.get("/quizzes/{quiz_id}/attempts")
def quiz_attempts(quiz_id: int):
    with get_db() as conn:
        _get_quiz_or_404(conn, quiz_id)
        rows = conn.execute(
            "SELECT * FROM quiz_attempts WHERE quiz_id = ? AND status = 'completed' "
            "ORDER BY id DESC",
            (quiz_id,),
        ).fetchall()
    return {"attempts": [dict(r) for r in rows]}


@router.get("/attempts")
def list_attempts():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT a.*, q.title AS quiz_title FROM quiz_attempts a "
            "JOIN quizzes q ON q.id = a.quiz_id WHERE a.status = 'completed' "
            "ORDER BY a.id DESC LIMIT 200"
        ).fetchall()
    return {"attempts": [dict(r) for r in rows]}


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: int):
    with get_db() as conn:
        return _attempt_review(conn, attempt_id)