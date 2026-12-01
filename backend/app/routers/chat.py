"""Conversations and RAG chat."""

import json
import sqlite3

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import get_settings
from app.database import get_db, json_loads, log_activity
from app.services import rag

router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None
    document_ids: list[int] | None = None


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", max_length=120)
    document_ids: list[int] = Field(default_factory=list)


def _message_out(row: sqlite3.Row) -> dict:
    msg = dict(row)
    msg["sources"] = json_loads(msg.get("sources"), [])
    return msg


def _conversation_out(row: sqlite3.Row) -> dict:
    convo = dict(row)
    convo["document_ids"] = json_loads(convo.get("document_ids"), [])
    return convo


def _resolve_doc_ids(conn: sqlite3.Connection, requested: list[int] | None) -> list[int]:
    ready = [
        r["id"]
        for r in conn.execute("SELECT id FROM documents WHERE status = 'ready'").fetchall()
    ]
    if not ready:
        raise HTTPException(
            status_code=400,
            detail="No processed documents yet. Upload a document and wait for it to finish processing.",
        )
    if requested:
        ids = [i for i in requested if i in ready]
        if not ids:
            raise HTTPException(
                status_code=400,
                detail="The selected documents are not ready or no longer exist.",
            )
        return ids
    return ready


def _load_history(conn: sqlite3.Connection, conversation_id: int) -> list[dict[str, str]]:
    limit = get_settings().history_messages
    rows = conn.execute(
        "SELECT role, content FROM messages WHERE conversation_id = ? "
        "ORDER BY id DESC LIMIT ?",
        (conversation_id, limit),
    ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


@router.post("/chat")
async def chat(body: ChatRequest):
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Please type a question.")

    with get_db() as conn:
        convo = None
        if body.conversation_id is not None:
            convo = conn.execute(
                "SELECT * FROM conversations WHERE id = ?", (body.conversation_id,)
            ).fetchone()
            if convo is None:
                raise HTTPException(status_code=404, detail="Conversation not found.")
        requested = body.document_ids
        if requested is None and convo is not None:
            requested = json_loads(convo["document_ids"], []) or None
        doc_ids = _resolve_doc_ids(conn, requested)
        history = _load_history(conn, convo["id"]) if convo else []

    result = await rag.answer_question(question, doc_ids, history)

    with get_db() as conn:
        if convo is None:
            cur = conn.execute(
                "INSERT INTO conversations (title, document_ids) VALUES (?, ?)",
                (question[:60], json.dumps(body.document_ids or [])),
            )
            conversation_id = cur.lastrowid
        else:
            conversation_id = convo["id"]
            if convo["title"] == "New conversation":
                conn.execute(
                    "UPDATE conversations SET title = ? WHERE id = ?",
                    (question[:60], conversation_id),
                )

        user_id = conn.execute(
            "INSERT INTO messages (conversation_id, role, content) VALUES (?, 'user', ?)",
            (conversation_id, question),
        ).lastrowid
        assistant_id = conn.execute(
            "INSERT INTO messages (conversation_id, role, content, sources) "
            "VALUES (?, 'assistant', ?, ?)",
            (conversation_id, result["answer"], json.dumps(result["sources"])),
        ).lastrowid
        conn.execute(
            "UPDATE conversations SET updated_at = datetime('now') WHERE id = ?",
            (conversation_id,),
        )
        log_activity(conn, "chat", f"Asked: {question[:60]}")
        user_msg = conn.execute("SELECT * FROM messages WHERE id = ?", (user_id,)).fetchone()
        assistant_msg = conn.execute(
            "SELECT * FROM messages WHERE id = ?", (assistant_id,)
        ).fetchone()

    return {
        "conversation_id": conversation_id,
        "user_message": _message_out(user_msg),
        "assistant_message": _message_out(assistant_msg),
    }


@router.get("/conversations")
def list_conversations():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) "
            "AS message_count FROM conversations c "
            "ORDER BY c.updated_at DESC, c.id DESC LIMIT 100"
        ).fetchall()
    return {"conversations": [_conversation_out(r) for r in rows]}


@router.post("/conversations")
def create_conversation(body: ConversationCreate):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO conversations (title, document_ids) VALUES (?, ?)",
            (body.title.strip() or "New conversation", json.dumps(body.document_ids)),
        )
        row = conn.execute(
            "SELECT * FROM conversations WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return _conversation_out(row)


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int):
    with get_db() as conn:
        convo = conn.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
        ).fetchone()
        if convo is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        messages = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC",
            (conversation_id,),
        ).fetchall()
    result = _conversation_out(convo)
    result["messages"] = [_message_out(m) for m in messages]
    return result


@router.delete("/conversations/{conversation_id}/messages")
def clear_conversation(conversation_id: int):
    with get_db() as conn:
        convo = conn.execute(
            "SELECT id FROM conversations WHERE id = ?", (conversation_id,)
        ).fetchone()
        if convo is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
    return {"cleared": conversation_id}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int):
    with get_db() as conn:
        cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": conversation_id}


@router.get("/chat/suggestions")
def suggestions(document_ids: str = Query(default="")):
    ids: list[int] = []
    for part in document_ids.split(","):
        part = part.strip()
        if part.isdigit():
            ids.append(int(part))

    with get_db() as conn:
        if ids:
            marks = ",".join("?" for _ in ids)
            rows = conn.execute(
                f"SELECT topics FROM documents WHERE status = 'ready' AND id IN ({marks})", ids
            ).fetchall()
        else:
            rows = conn.execute("SELECT topics FROM documents WHERE status = 'ready'").fetchall()

    topics: list[str] = []
    for row in rows:
        for topic in json_loads(row["topics"], []):
            if topic not in topics:
                topics.append(topic)

    result = [
        "Give me a summary of the main points.",
        "What are the key definitions I should know?",
    ]
    for topic in topics[:4]:
        result.append(f"Explain {topic} in simple terms.")
    if not topics:
        result.append("What topics does this material cover?")
    return {"suggestions": result[:6]}