"""Background pipeline: parse -> chunk -> embed -> store."""

import asyncio
import json
import logging

from app.config import get_settings
from app.database import get_db, log_activity
from app.services import embeddings, vector_store
from app.services.chunker import chunk_pages
from app.services.document_parser import ParseError, parse_document
from app.services.ollama_client import OllamaError
from app.services.vector_store import VectorStoreError

logger = logging.getLogger("documind.processor")

PROGRESS: dict[int, dict] = {}
_ACTIVE: set[int] = set()
_lock = asyncio.Lock()  # process one document at a time (8 GB RAM friendly)


def is_active(doc_id: int) -> bool:
    return doc_id in _ACTIVE


def _set_progress(doc_id: int, stage: str, percent: int) -> None:
    PROGRESS[doc_id] = {"stage": stage, "percent": percent}


def recover_interrupted() -> None:
    """Documents left 'processing' by a server restart are marked failed."""
    with get_db() as conn:
        conn.execute(
            "UPDATE documents SET status = 'failed', error_message = ? "
            "WHERE status = 'processing'",
            ("Processing was interrupted when the server stopped. Click Reprocess to try again.",),
        )


async def _fail(doc_id: int, message: str) -> None:
    logger.warning("Document %s failed: %s", doc_id, message)
    try:
        await vector_store.delete_document(doc_id)
    except Exception:
        pass
    with get_db() as conn:
        conn.execute(
            "UPDATE documents SET status = 'failed', error_message = ?, chunk_count = 0 "
            "WHERE id = ?",
            (message, doc_id),
        )


async def _run(doc_id: int) -> None:
    s = get_settings()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if row is None:
        return

    path = s.upload_dir / row["stored_name"]
    name = row["original_name"]
    try:
        if not path.exists():
            raise ParseError("The stored file is missing. Please upload it again.")

        _set_progress(doc_id, "Extracting text", 5)
        parsed = await asyncio.to_thread(parse_document, path, row["file_type"])

        _set_progress(doc_id, "Splitting into chunks", 20)
        chunks = chunk_pages(parsed.pages, s.chunk_size, s.chunk_overlap)
        if not chunks:
            raise ParseError("No readable text found in this file.")

        await vector_store.delete_document(doc_id)  # clean slate (reprocess)
        total = len(chunks)
        batch = 16
        for start in range(0, total, batch):
            part = chunks[start : start + batch]
            vectors = await embeddings.embed_documents([c.embed_text for c in part])
            await vector_store.add_chunks(doc_id, name, part, vectors)
            done = min(start + batch, total)
            _set_progress(
                doc_id, f"Embedding chunks ({done}/{total})", 20 + int(75 * done / total)
            )

        with get_db() as conn:
            conn.execute(
                "UPDATE documents SET status = 'ready', error_message = NULL, "
                "page_count = ?, chunk_count = ?, topics = ? WHERE id = ?",
                (parsed.total_units, total, json.dumps(parsed.topics[:60]), doc_id),
            )
            log_activity(conn, "processed", f"Processed {name} ({total} chunks)")
    except (ParseError, OllamaError, VectorStoreError) as exc:
        await _fail(doc_id, str(exc))
    except Exception as exc:
        logger.exception("Unexpected processing error")
        await _fail(doc_id, f"Unexpected error while processing: {exc}")


async def process_document(doc_id: int) -> None:
    _ACTIVE.add(doc_id)
    _set_progress(doc_id, "Waiting in queue", 0)
    try:
        async with _lock:
            await _run(doc_id)
    finally:
        _ACTIVE.discard(doc_id)
        PROGRESS.pop(doc_id, None)