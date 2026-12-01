"""Flashcard study: list, track progress, delete."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.database import get_db
from app.schemas import FlashcardStatus

router = APIRouter(prefix="/api/flashcards", tags=["flashcards"])


class StatusUpdate(BaseModel):
    status: FlashcardStatus


def _filters(document_id: int | None, topic: str | None) -> tuple[list[str], list]:
    where: list[str] = []
    params: list = []
    if document_id is not None:
        where.append("document_id = ?")
        params.append(document_id)
    if topic:
        where.append("topic = ?")
        params.append(topic)
    return where, params


@router.get("")
def list_flashcards(
    status: str | None = None,
    document_id: int | None = None,
    topic: str | None = None,
):
    where, params = _filters(document_id, topic)
    stats_where = ("WHERE " + " AND ".join(where)) if where else ""

    list_where = list(where)
    list_params = list(params)
    if status:
        list_where.append("status = ?")
        list_params.append(status)
    sql = "SELECT * FROM flashcards"
    if list_where:
        sql += " WHERE " + " AND ".join(list_where)
    sql += " ORDER BY id DESC"

    with get_db() as conn:
        cards = [dict(r) for r in conn.execute(sql, list_params).fetchall()]
        rows = conn.execute(
            f"SELECT status, COUNT(*) AS c FROM flashcards {stats_where} GROUP BY status",
            params,
        ).fetchall()
        topics = [
            r["topic"]
            for r in conn.execute(
                "SELECT DISTINCT topic FROM flashcards ORDER BY topic"
            ).fetchall()
        ]

    counts = {r["status"]: r["c"] for r in rows}
    stats = {
        "total": sum(counts.values()),
        "new": counts.get("new", 0),
        "understood": counts.get("understood", 0),
        "revision": counts.get("revision", 0),
    }
    return {"flashcards": cards, "stats": stats, "topics": topics}


@router.put("/{card_id}/status")
def update_status(card_id: int, body: StatusUpdate):
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE flashcards SET status = ? WHERE id = ?", (body.status, card_id)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Flashcard not found.")
        row = conn.execute("SELECT * FROM flashcards WHERE id = ?", (card_id,)).fetchone()
    return dict(row)


@router.post("/reset")
def reset_progress(document_id: int | None = None, topic: str | None = None):
    where, params = _filters(document_id, topic)
    sql = "UPDATE flashcards SET status = 'new'"
    if where:
        sql += " WHERE " + " AND ".join(where)
    with get_db() as conn:
        cur = conn.execute(sql, params)
    return {"reset": cur.rowcount}


@router.delete("/{card_id}")
def delete_flashcard(card_id: int):
    with get_db() as conn:
        row = conn.execute(
            "SELECT question_id FROM flashcards WHERE id = ?", (card_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Flashcard not found.")
        conn.execute("DELETE FROM flashcards WHERE id = ?", (card_id,))
        if row["question_id"] is not None:
            conn.execute("DELETE FROM questions WHERE id = ?", (row["question_id"],))
    return {"deleted": card_id}