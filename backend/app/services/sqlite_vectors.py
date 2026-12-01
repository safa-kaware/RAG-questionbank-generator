"""Lightweight vector store: SQLite rows + numpy cosine search.

Used in the free cloud demo, where ChromaDB is too heavy. Study documents have
only hundreds of chunks, so a brute-force search is instant.
"""

from typing import Any

import numpy as np

from app.config import get_settings
from app.database import get_db
from app.services.chunker import Chunk

_SCHEMA = """
CREATE TABLE IF NOT EXISTS vector_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER NOT NULL,
    doc_name TEXT NOT NULL DEFAULT '',
    page INTEGER NOT NULL DEFAULT 0,
    label TEXT NOT NULL DEFAULT '',
    section TEXT NOT NULL DEFAULT '',
    chunk_index INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL,
    embed_model TEXT NOT NULL,
    embedding BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_vector_doc ON vector_chunks(doc_id);
"""

_ready = False


def _ensure(conn) -> None:
    global _ready
    if not _ready:
        conn.executescript(_SCHEMA)
        _ready = True


def add(doc_id: int, doc_name: str, chunks: list[Chunk], vectors: list[list[float]]) -> None:
    model = get_settings().embed_model
    rows = [
        (
            doc_id,
            doc_name,
            c.page,
            c.label,
            c.section or "",
            c.index,
            c.text,
            model,
            np.asarray(v, dtype=np.float32).tobytes(),
        )
        for c, v in zip(chunks, vectors)
    ]
    with get_db() as conn:
        _ensure(conn)
        conn.executemany(
            "INSERT INTO vector_chunks (doc_id, doc_name, page, label, section, "
            "chunk_index, text, embed_model, embedding) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )


def delete(doc_id: int) -> None:
    with get_db() as conn:
        _ensure(conn)
        conn.execute("DELETE FROM vector_chunks WHERE doc_id = ?", (doc_id,))


def query(embedding: list[float], doc_ids: list[int] | None, top_k: int) -> list[dict[str, Any]]:
    model = get_settings().embed_model
    sql = (
        "SELECT doc_id, doc_name, page, label, section, text, embedding "
        "FROM vector_chunks WHERE embed_model = ?"
    )
    params: list[Any] = [model]
    if doc_ids:
        sql += " AND doc_id IN (" + ",".join("?" for _ in doc_ids) + ")"
        params.extend(doc_ids)

    with get_db() as conn:
        _ensure(conn)
        rows = conn.execute(sql, params).fetchall()
    if not rows:
        return []

    matrix = np.vstack([np.frombuffer(r["embedding"], dtype=np.float32) for r in rows])
    q = np.asarray(embedding, dtype=np.float32)
    if matrix.shape[1] != q.shape[0]:
        raise ValueError("embedding dimension mismatch")

    norms = np.linalg.norm(matrix, axis=1) * (np.linalg.norm(q) or 1.0)
    sims = (matrix @ q) / np.where(norms == 0, 1.0, norms)
    order = np.argsort(-sims)[: max(1, top_k)]

    hits: list[dict[str, Any]] = []
    for i in order:
        r = rows[int(i)]
        hits.append(
            {
                "text": r["text"],
                "doc_id": r["doc_id"],
                "doc_name": r["doc_name"],
                "page": r["page"],
                "label": r["label"],
                "section": r["section"],
                "distance": float(1.0 - sims[int(i)]),
            }
        )
    return hits


def get_chunks(doc_ids: list[int] | None, section: str | None, limit: int) -> list[dict[str, Any]]:
    model = get_settings().embed_model
    sql = (
        "SELECT doc_id, doc_name, page, label, section, chunk_index, text "
        "FROM vector_chunks WHERE embed_model = ?"
    )
    params: list[Any] = [model]
    if doc_ids:
        sql += " AND doc_id IN (" + ",".join("?" for _ in doc_ids) + ")"
        params.extend(doc_ids)
    if section:
        sql += " AND section = ?"
        params.append(section)
    sql += " ORDER BY doc_id, chunk_index LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        _ensure(conn)
        rows = conn.execute(sql, params).fetchall()
    return [
        {
            "text": r["text"],
            "doc_id": r["doc_id"],
            "doc_name": r["doc_name"],
            "page": r["page"],
            "label": r["label"],
            "section": r["section"],
            "chunk_index": r["chunk_index"],
        }
        for r in rows
    ]