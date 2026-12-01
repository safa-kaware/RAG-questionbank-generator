"""Question generation and question-bank management."""

import asyncio
import uuid

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.database import get_db, log_activity
from app.schemas import Difficulty, QuestionType
from app.services import question_generator
from app.services.question_generator import TYPE_LABELS
from app.services.question_store import (
    attach_options,
    get_by_ids,
    insert_question,
    replace_content,
)

router = APIRouter(prefix="/api/questions", tags=["questions"])

# Only one generation at a time (the laptop has limited RAM).
_gen_lock = asyncio.Lock()

SCOPES = {"saved", "unsaved", "all"}


class GenerateRequest(BaseModel):
    document_id: int
    topic: str | None = Field(default=None, max_length=200)
    question_type: QuestionType
    count: int = Field(default=5, ge=1, le=20)
    difficulty: Difficulty = "medium"


class SavedUpdate(BaseModel):
    saved: bool


class SaveBatch(BaseModel):
    question_ids: list[int] = Field(min_length=1, max_length=500)


def _get_question_or_404(conn, question_id: int):
    row = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    return row


@router.post("/generate")
async def generate(body: GenerateRequest):
    with get_db() as conn:
        doc = conn.execute(
            "SELECT * FROM documents WHERE id = ?", (body.document_id,)
        ).fetchone()
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        if doc["status"] != "ready":
            raise HTTPException(
                status_code=400, detail="This document has not finished processing yet."
            )
        avoid = [
            r["question_text"]
            for r in conn.execute(
                "SELECT question_text FROM questions WHERE document_id = ? "
                "AND question_type = ? ORDER BY id DESC LIMIT 15",
                (body.document_id, body.question_type),
            ).fetchall()
        ]

    topic = (body.topic or "").strip() or None
    async with _gen_lock:
        generated = await question_generator.generate_questions(
            doc_id=body.document_id,
            qtype=body.question_type,
            count=body.count,
            difficulty=body.difficulty,
            topic=topic,
            avoid=avoid,
        )

    batch_id = uuid.uuid4().hex[:12]
    is_flashcard = body.question_type == "flashcard"
    with get_db() as conn:
        ids: list[int] = []
        for data in generated:
            question_id = insert_question(
                conn,
                document_id=doc["id"],
                document_name=doc["original_name"],
                topic=data["topic"],
                question_type=body.question_type,
                difficulty=body.difficulty,
                data=data,
                batch_id=batch_id,
                is_saved=is_flashcard,  # flashcards are kept automatically
            )
            if is_flashcard:
                conn.execute(
                    "INSERT INTO flashcards (document_id, question_id, front, back, "
                    "topic, source_ref) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        doc["id"],
                        question_id,
                        data["question_text"],
                        data["answer_text"],
                        data["topic"],
                        data["source_ref"],
                    ),
                )
            ids.append(question_id)
        label = TYPE_LABELS[body.question_type]
        log_activity(
            conn, "generate", f"Generated {len(ids)} {label} from {doc['original_name']}"
        )
        questions = get_by_ids(conn, ids)

    message = f"Generated {len(ids)} {label}."
    if len(ids) < body.count:
        message = (
            f"Generated {len(ids)} of {body.count} requested. The local model produced "
            "some invalid items; click Generate again for more."
        )
    return {
        "batch_id": batch_id,
        "requested": body.count,
        "generated": len(ids),
        "message": message,
        "questions": questions,
    }


@router.get("")
def list_questions(
    scope: str = "saved",
    document_id: int | None = None,
    topic: str | None = None,
    difficulty: str | None = None,
    question_type: str | None = Query(default=None, alias="type"),
    search: str | None = None,
    batch_id: str | None = None,
    limit: int = Query(default=300, ge=1, le=1000),
):
    if scope not in SCOPES:
        raise HTTPException(status_code=400, detail="scope must be saved, unsaved or all.")

    where: list[str] = []
    params: list = []
    if scope == "saved":
        where.append("is_saved = 1")
    elif scope == "unsaved":
        where.append("is_saved = 0")
    if document_id is not None:
        where.append("document_id = ?")
        params.append(document_id)
    if topic:
        where.append("topic = ?")
        params.append(topic)
    if difficulty:
        where.append("difficulty = ?")
        params.append(difficulty)
    if question_type:
        where.append("question_type = ?")
        params.append(question_type)
    if batch_id:
        where.append("batch_id = ?")
        params.append(batch_id)
    if search and search.strip():
        where.append("(question_text LIKE ? OR answer_text LIKE ?)")
        like = f"%{search.strip()}%"
        params.extend([like, like])

    sql = "SELECT * FROM questions"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
        questions = attach_options(conn, rows)
    return {"questions": questions, "count": len(questions)}


@router.get("/topics")
def list_topics(scope: str = "saved"):
    if scope not in SCOPES:
        raise HTTPException(status_code=400, detail="scope must be saved, unsaved or all.")
    condition = {"saved": "WHERE is_saved = 1", "unsaved": "WHERE is_saved = 0", "all": ""}[scope]
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT topic, COUNT(*) AS count FROM questions {condition} "
            "GROUP BY topic ORDER BY topic"
        ).fetchall()
    return {"topics": [{"topic": r["topic"], "count": r["count"]} for r in rows]}


@router.post("/save-batch")
def save_batch(body: SaveBatch):
    ids = list(dict.fromkeys(body.question_ids))
    marks = ",".join("?" for _ in ids)
    with get_db() as conn:
        cur = conn.execute(
            f"UPDATE questions SET is_saved = 1 WHERE id IN ({marks})", ids
        )
        if cur.rowcount:
            log_activity(conn, "save", f"Saved {cur.rowcount} questions to the bank")
    return {"saved": cur.rowcount}


@router.put("/{question_id}/saved")
def set_saved(question_id: int, body: SavedUpdate):
    with get_db() as conn:
        _get_question_or_404(conn, question_id)
        conn.execute(
            "UPDATE questions SET is_saved = ? WHERE id = ?",
            (1 if body.saved else 0, question_id),
        )
        question = get_by_ids(conn, [question_id])[0]
    return question


@router.delete("/{question_id}")
def delete_question(question_id: int):
    with get_db() as conn:
        _get_question_or_404(conn, question_id)
        conn.execute("DELETE FROM flashcards WHERE question_id = ?", (question_id,))
        conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
    return {"deleted": question_id}


@router.post("/{question_id}/regenerate")
async def regenerate(question_id: int):
    with get_db() as conn:
        row = _get_question_or_404(conn, question_id)
        doc = None
        if row["document_id"] is not None:
            doc = conn.execute(
                "SELECT * FROM documents WHERE id = ?", (row["document_id"],)
            ).fetchone()
        if doc is None or doc["status"] != "ready":
            raise HTTPException(
                status_code=400,
                detail="The source document is no longer available, so this question cannot be regenerated.",
            )
        recent = [
            r["question_text"]
            for r in conn.execute(
                "SELECT question_text FROM questions WHERE document_id = ? "
                "AND question_type = ? AND id != ? ORDER BY id DESC LIMIT 10",
                (row["document_id"], row["question_type"], question_id),
            ).fetchall()
        ]

    topic = row["topic"] if row["topic"] and row["topic"] != "General" else None
    async with _gen_lock:
        generated = await question_generator.generate_questions(
            doc_id=row["document_id"],
            qtype=row["question_type"],
            count=1,
            difficulty=row["difficulty"],
            topic=topic,
            avoid=[row["question_text"]] + recent,
            fallback_to_all=True,
        )
    data = generated[0]

    with get_db() as conn:
        _get_question_or_404(conn, question_id)
        replace_content(conn, question_id, data)
        if row["question_type"] == "flashcard":
            conn.execute(
                "UPDATE flashcards SET front = ?, back = ?, source_ref = ?, "
                "status = 'new' WHERE question_id = ?",
                (data["question_text"], data["answer_text"], data["source_ref"], question_id),
            )
        log_activity(conn, "regenerate", f"Regenerated a {TYPE_LABELS[row['question_type']][:-1]}")
        question = get_by_ids(conn, [question_id])[0]
    return question