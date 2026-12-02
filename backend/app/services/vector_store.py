"""Vector storage: ChromaDB (local default) or SQLite (lightweight cloud mode)."""

import asyncio
import logging
import re
from typing import Any

from app.config import get_settings
from app.services import sqlite_vectors
from app.services.chunker import Chunk

logger = logging.getLogger("documind.vectors")

_client = None
_collection = None


class VectorStoreError(Exception):
    status_code = 500


def _use_sqlite() -> bool:
    s = get_settings()
    return s.vector_backend.strip().lower() == "sqlite" or s.embed_mode == "keyword"


def _slug(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").lower()


# ------------------------------------------------------------- ChromaDB
def _get_client():
    global _client
    if _client is None:
        import chromadb  # imported lazily: not installed in the lightweight cloud build
        from chromadb.config import Settings as ChromaSettings

        s = get_settings()
        s.ensure_dirs()
        _client = chromadb.PersistentClient(
            path=str(s.chroma_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    return _client


def _get_collection():
    """One collection per embedding model, so vectors never get mixed."""
    global _collection
    name = f"chunks_{_slug(get_settings().embed_model)}"[:60].rstrip("_")
    if _collection is None or _collection.name != name:
        _collection = _get_client().get_or_create_collection(
            name=name, metadata={"hnsw:space": "cosine"}
        )
    return _collection


def _where(doc_ids: list[int] | None, section: str | None = None) -> dict | None:
    conditions: list[dict] = []
    if doc_ids:
        conditions.append({"doc_id": {"$in": list(doc_ids)}})
    if section:
        conditions.append({"section": section})
    if not conditions:
        return None
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


def _friendly(exc: Exception) -> str:
    text = str(exc)
    if "dimension" in text.lower():
        return (
            "The embedding model changed since this document was processed. "
            "Open My Documents and click Reprocess."
        )
    return f"Vector database error: {text}"


async def _run(func, *args):
    try:
        return await asyncio.to_thread(func, *args)
    except VectorStoreError:
        raise
    except Exception as exc:
        logger.exception("Vector store failure")
        raise VectorStoreError(_friendly(exc))


def _add_sync(doc_id: int, doc_name: str, chunks: list[Chunk], vectors: list[list[float]]):
    col = _get_collection()
    step = 100
    for i in range(0, len(chunks), step):
        part = chunks[i : i + step]
        col.add(
            ids=[f"{doc_id}-{c.index}" for c in part],
            documents=[c.text for c in part],
            embeddings=vectors[i : i + step],
            metadatas=[
                {
                    "doc_id": doc_id,
                    "doc_name": doc_name,
                    "page": c.page,
                    "label": c.label,
                    "section": c.section or "",
                    "chunk_index": c.index,
                }
                for c in part
            ],
        )


def _delete_sync(doc_id: int):
    client = _get_client()
    for item in client.list_collections():
        name = getattr(item, "name", item)
        if str(name).startswith("chunks_"):
            client.get_collection(name).delete(where={"doc_id": doc_id})


def _query_sync(embedding: list[float], doc_ids: list[int] | None, top_k: int):
    col = _get_collection()
    total = col.count()
    if total == 0:
        return []
    res = col.query(
        query_embeddings=[embedding],
        n_results=max(1, min(top_k, total)),
        where=_where(doc_ids),
        include=["documents", "metadatas", "distances"],
    )
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]
    hits: list[dict[str, Any]] = []
    for text, meta, dist in zip(docs, metas, dists):
        hits.append(
            {
                "text": text,
                "doc_id": meta.get("doc_id"),
                "doc_name": meta.get("doc_name", ""),
                "page": meta.get("page", 0),
                "label": meta.get("label", ""),
                "section": meta.get("section", ""),
                "distance": float(dist),
            }
        )
    return hits


def _get_chunks_sync(doc_ids: list[int] | None, section: str | None, limit: int):
    col = _get_collection()
    res = col.get(
        where=_where(doc_ids, section),
        include=["documents", "metadatas"],
        limit=limit,
    )
    items: list[dict[str, Any]] = []
    for text, meta in zip(res.get("documents") or [], res.get("metadatas") or []):
        items.append(
            {
                "text": text,
                "doc_id": meta.get("doc_id"),
                "doc_name": meta.get("doc_name", ""),
                "page": meta.get("page", 0),
                "label": meta.get("label", ""),
                "section": meta.get("section", ""),
                "chunk_index": meta.get("chunk_index", 0),
            }
        )
    items.sort(key=lambda x: (x["doc_id"] or 0, x["chunk_index"]))
    return items


# ---------------------------------------------------------- async API
async def add_chunks(
    doc_id: int, doc_name: str, chunks: list[Chunk], vectors: list[list[float]]
) -> None:
    func = sqlite_vectors.add if _use_sqlite() else _add_sync
    await _run(func, doc_id, doc_name, chunks, vectors)


async def delete_document(doc_id: int) -> None:
    func = sqlite_vectors.delete if _use_sqlite() else _delete_sync
    await _run(func, doc_id)


async def query(
    embedding: list[float],
    doc_ids: list[int] | None,
    top_k: int,
    query_text: str = "",
) -> list[dict[str, Any]]:
    if _use_sqlite():
        return await _run(sqlite_vectors.query, embedding, doc_ids, top_k, query_text)
    return await _run(_query_sync, embedding, doc_ids, top_k)


async def get_chunks(
    doc_ids: list[int] | None, section: str | None = None, limit: int = 200
) -> list[dict[str, Any]]:
    func = sqlite_vectors.get_chunks if _use_sqlite() else _get_chunks_sync
    return await _run(func, doc_ids, section, limit)