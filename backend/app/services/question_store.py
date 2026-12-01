"""Database helpers shared by the question, quiz and flashcard routers."""

import json
import sqlite3
from typing import Any

from app.database import json_loads


def attach_options(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    """Convert question rows into dicts with parsed JSON fields and their options."""
    ids = [r["id"] for r in rows]
    options_by_question: dict[int, list[dict[str, Any]]] = {i: [] for i in ids}
    if ids:
        marks = ",".join("?" for _ in ids)
        option_rows = conn.execute(
            f"SELECT * FROM question_options WHERE question_id IN ({marks}) "
            "ORDER BY position, id",
            ids,
        ).fetchall()
        for opt in option_rows:
            options_by_question[opt["question_id"]].append(
                {
                    "id": opt["id"],
                    "label": opt["label"],
                    "text": opt["option_text"],
                    "is_correct": bool(opt["is_correct"]),
                }
            )

    result: list[dict[str, Any]] = []
    for row in rows:
        question = dict(row)
        question["keywords"] = json_loads(question.get("keywords"), [])
        question["key_points"] = json_loads(question.get("key_points"), [])
        question["is_saved"] = bool(question["is_saved"])
        question["options"] = options_by_question.get(question["id"], [])
        result.append(question)
    return result


def get_by_ids(conn: sqlite3.Connection, ids: list[int]) -> list[dict[str, Any]]:
    """Fetch questions (with options) in the same order as `ids`."""
    if not ids:
        return []
    marks = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT * FROM questions WHERE id IN ({marks})", ids
    ).fetchall()
    by_id = {q["id"]: q for q in attach_options(conn, rows)}
    return [by_id[i] for i in ids if i in by_id]


def _insert_options(conn: sqlite3.Connection, question_id: int, options: list[dict]) -> None:
    for position, option in enumerate(options):
        conn.execute(
            "INSERT INTO question_options (question_id, label, option_text, "
            "is_correct, position) VALUES (?, ?, ?, ?, ?)",
            (
                question_id,
                option["label"],
                option["text"],
                1 if option["is_correct"] else 0,
                position,
            ),
        )


def insert_question(
    conn: sqlite3.Connection,
    *,
    document_id: int | None,
    document_name: str,
    topic: str,
    question_type: str,
    difficulty: str,
    data: dict[str, Any],
    batch_id: str,
    is_saved: bool,
) -> int:
    cur = conn.execute(
        "INSERT INTO questions (document_id, document_name, topic, question_type, "
        "difficulty, question_text, answer_text, explanation, keywords, key_points, "
        "source_ref, is_saved, batch_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            document_id,
            document_name,
            topic,
            question_type,
            difficulty,
            data["question_text"],
            data.get("answer_text", ""),
            data.get("explanation", ""),
            json.dumps(data.get("keywords", [])),
            json.dumps(data.get("key_points", [])),
            data.get("source_ref", ""),
            1 if is_saved else 0,
            batch_id,
        ),
    )
    question_id = cur.lastrowid
    _insert_options(conn, question_id, data.get("options", []))
    return question_id


def replace_content(conn: sqlite3.Connection, question_id: int, data: dict[str, Any]) -> None:
    """Overwrite a question's content (used by Regenerate), keeping its identity."""
    conn.execute(
        "UPDATE questions SET question_text = ?, answer_text = ?, explanation = ?, "
        "keywords = ?, key_points = ?, source_ref = ?, created_at = datetime('now') "
        "WHERE id = ?",
        (
            data["question_text"],
            data.get("answer_text", ""),
            data.get("explanation", ""),
            json.dumps(data.get("keywords", [])),
            json.dumps(data.get("key_points", [])),
            data.get("source_ref", ""),
            question_id,
        ),
    )
    conn.execute("DELETE FROM question_options WHERE question_id = ?", (question_id,))
    _insert_options(conn, question_id, data.get("options", []))