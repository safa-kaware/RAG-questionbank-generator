"""Lightweight search store: SQLite rows.

Two modes:
  * semantic: numpy cosine similarity over stored embeddings
  * keyword (free cloud demo): BM25 ranking with a coverage score, no embeddings at all
"""

import math
import re
from collections import Counter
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

# Filler words, question words, and words that refer to the FILE rather than its content.
_STOP = set(
    """
a an the and or but if then else of in on at to for from by with without about into onto over under
is are was were be been being am do does did done doing have has had having can could may might must
shall should will would i me my mine we us our you your he him his she her it its they them their this
that these those there here what which who whom whose when where why how whether not no nor so than too
very just also only more most some any each other such own same both few many much give gave tell told
show list explain describe define definition definitions discuss summarize summarise summary overview
main key important points point simple simply terms term basic basics general know knowing understand
material materials document documents notes note uploaded topic topics cover covers covered example
examples use used using like please difference differences between compare comparison
ppt pptx powerpoint pdf doc docx txt file files slide slides presentation presentations deck page pages
session sessions lecture lectures chapter chapters course text content contents whole entire full all
everything through going outline agenda
""".split()
)

# Words that signal "give me an overview of the whole material".
_OVERVIEW_WORDS = {
    "topic", "topics", "summary", "summarize", "summarise", "overview", "outline",
    "contents", "agenda", "cover", "covers", "covered", "about", "explain", "everything",
}


def _model_key() -> str:
    s = get_settings()
    return "keyword" if s.embed_mode == "keyword" else s.embed_model


def _ensure(conn) -> None:
    global _ready
    if not _ready:
        conn.executescript(_SCHEMA)
        _ready = True


# --------------------------------------------------------------- writing
def add(doc_id: int, doc_name: str, chunks: list[Chunk], vectors: list[list[float]]) -> None:
    model = _model_key()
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
            np.asarray(v, dtype=np.float32).tobytes() if v else b"",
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


# --------------------------------------------------------------- reading
def _load_rows(doc_ids: list[int] | None, with_embedding: bool = False):
    columns = "doc_id, doc_name, page, label, section, chunk_index, text"
    if with_embedding:
        columns += ", embedding"
    sql = f"SELECT {columns} FROM vector_chunks WHERE embed_model = ?"
    params: list[Any] = [_model_key()]
    if doc_ids:
        sql += " AND doc_id IN (" + ",".join("?" for _ in doc_ids) + ")"
        params.extend(doc_ids)
    sql += " ORDER BY doc_id, chunk_index"
    with get_db() as conn:
        _ensure(conn)
        return conn.execute(sql, params).fetchall()


def _hit(row, distance: float) -> dict[str, Any]:
    return {
        "text": row["text"],
        "doc_id": row["doc_id"],
        "doc_name": row["doc_name"],
        "page": row["page"],
        "label": row["label"],
        "section": row["section"],
        "distance": float(distance),
    }


def _spread(rows, top_k: int) -> list[dict[str, Any]]:
    """Pick passages evenly spread across the material (for overview-style requests)."""
    top_k = max(1, top_k)
    step = max(1, len(rows) // top_k)
    return [_hit(r, 0.3) for r in rows[::step][:top_k]]


def _stem(word: str) -> str:
    for suffix in ("ization", "ations", "ation", "ings", "ing", "ies", "ied", "ers", "er", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            word = word[: -len(suffix)]
            break
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


def _tokens(text: str) -> list[str]:
    return [
        _stem(t)
        for t in re.findall(r"[a-z0-9]+", text.lower())
        if len(t) > 1 and t not in _STOP
    ]


def _keyword_query(query_text: str, doc_ids: list[int] | None, top_k: int) -> list[dict[str, Any]]:
    rows = _load_rows(doc_ids)
    if not rows:
        return []

    raw_words = set(re.findall(r"[a-z]+", query_text.lower()))
    wants_overview = bool(raw_words & _OVERVIEW_WORDS)

    q_terms = list(dict.fromkeys(_tokens(query_text)))
    if not q_terms:
        # Generic request ("summarise the main points"): spread results across the material.
        return _spread(rows, top_k)

    counts = [Counter(_tokens(r["section"] + " " + r["text"])) for r in rows]
    lengths = [sum(c.values()) for c in counts]
    n = len(rows)
    avgdl = (sum(lengths) / n) or 1.0
    df = {t: sum(1 for c in counts if t in c) for t in q_terms}
    idf = {t: math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5)) for t in q_terms}
    total_idf = sum(idf.values()) or 1.0

    k1, b = 1.5, 0.75
    scored: list[tuple[float, int]] = []
    for i, (c, dl) in enumerate(zip(counts, lengths)):
        score = 0.0
        for t in q_terms:
            tf = c.get(t, 0)
            if tf:
                score += idf[t] * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))
        if score > 0:
            scored.append((score, i))

    if not scored:
        # Nothing matched. For overview-style questions, still summarise the material.
        return _spread(rows, top_k) if wants_overview else []

    scored.sort(reverse=True)
    top = scored[: max(1, top_k)]
    # Coverage: share of the question's (rarity-weighted) terms found in the best passages.
    matched = {t for _, i in top for t in q_terms if t in counts[i]}
    coverage = sum(idf[t] for t in matched) / total_idf
    distance = max(0.0, 1.0 - coverage)

    if wants_overview and distance > get_settings().max_distance:
        return _spread(rows, top_k)
    return [_hit(rows[i], distance) for _, i in top]


def _semantic_query(embedding: list[float], doc_ids: list[int] | None, top_k: int) -> list[dict[str, Any]]:
    rows = _load_rows(doc_ids, with_embedding=True)
    rows = [r for r in rows if r["embedding"]]
    if not rows:
        return []
    matrix = np.vstack([np.frombuffer(r["embedding"], dtype=np.float32) for r in rows])
    q = np.asarray(embedding, dtype=np.float32)
    if matrix.shape[1] != q.shape[0]:
        raise ValueError("embedding dimension mismatch")
    norms = np.linalg.norm(matrix, axis=1) * (np.linalg.norm(q) or 1.0)
    sims = (matrix @ q) / np.where(norms == 0, 1.0, norms)
    order = np.argsort(-sims)[: max(1, top_k)]
    return [_hit(rows[int(i)], 1.0 - sims[int(i)]) for i in order]


def query(
    embedding: list[float], doc_ids: list[int] | None, top_k: int, query_text: str = ""
) -> list[dict[str, Any]]:
    if get_settings().embed_mode == "keyword":
        return _keyword_query(query_text, doc_ids, top_k)
    return _semantic_query(embedding, doc_ids, top_k)


def get_chunks(doc_ids: list[int] | None, section: str | None, limit: int) -> list[dict[str, Any]]:
    rows = _load_rows(doc_ids)
    if section:
        rows = [r for r in rows if r["section"] == section]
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
        for r in rows[:limit]
    ]