"""Document upload, listing, deletion and reprocessing."""

import hashlib
import logging
import re
import sqlite3
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.config import get_settings
from app.database import get_db, json_loads, log_activity
from app.services import document_processor, vector_store

logger = logging.getLogger("documind.documents")
router = APIRouter(prefix="/api/documents", tags=["documents"])

ALLOWED_TYPES = {".pdf": "pdf", ".pptx": "pptx", ".docx": "docx", ".txt": "txt"}
LEGACY_HINTS = {
    ".ppt": "Old .ppt files are not supported. Open it in PowerPoint and save it as .pptx.",
    ".doc": "Old .doc files are not supported. Open it in Word and save it as .docx.",
}


class _Rejected(Exception):
    pass


def _safe_name(raw: str) -> str:
    name = Path(raw.replace("\\", "/")).name
    name = re.sub(r'[\x00-\x1f<>:"|?*]', "", name).strip()
    return name[:150] or "document"


async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    data = bytearray()
    while True:
        piece = await file.read(1024 * 1024)
        if not piece:
            break
        data.extend(piece)
        if len(data) > max_bytes:
            raise _Rejected(f"File is larger than {max_bytes // (1024 * 1024)} MB.")
    return bytes(data)


def _validate_content(ext: str, data: bytes) -> None:
    if not data:
        raise _Rejected("The file is empty.")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise _Rejected("This file is not a valid PDF.")
    if ext in (".pptx", ".docx") and not data.startswith(b"PK\x03\x04"):
        raise _Rejected(f"This file is not a valid {ext[1:].upper()} document.")
    if ext == ".txt" and b"\x00" in data[:4096]:
        raise _Rejected("This looks like a binary file, not plain text.")


def _doc_out(row: sqlite3.Row) -> dict:
    doc = dict(row)
    doc.pop("stored_name", None)
    doc.pop("file_hash", None)
    doc["topics"] = json_loads(doc.get("topics"), [])
    doc["progress"] = document_processor.PROGRESS.get(doc["id"])
    return doc


def _find_by_hash(digest: str):
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM documents WHERE file_hash = ?", (digest,)
        ).fetchone()


def _store_document(name: str, ext: str, data: bytes) -> tuple[str, dict]:
    s = get_settings()
    s.ensure_dirs()
    digest = hashlib.sha256(data).hexdigest()

    existing = _find_by_hash(digest)
    if existing:
        return "duplicate", _doc_out(existing)

    stored_name = f"{uuid.uuid4().hex}{ext}"
    path = s.upload_dir / stored_name
    path.write_bytes(data)
    try:
        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO documents (original_name, stored_name, file_type, "
                "file_size, file_hash, status) VALUES (?, ?, ?, ?, ?, 'processing')",
                (name, stored_name, ALLOWED_TYPES[ext], len(data), digest),
            )
            doc_id = cur.lastrowid
            log_activity(conn, "upload", f"Uploaded {name}")
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    except sqlite3.IntegrityError:
        path.unlink(missing_ok=True)
        existing = _find_by_hash(digest)
        if existing:
            return "duplicate", _doc_out(existing)
        raise
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return "accepted", _doc_out(row)


@router.post("/upload")
async def upload_documents(
    background_tasks: BackgroundTasks, files: list[UploadFile] = File(...)
):
    s = get_settings()
    results: list[dict] = []
    for file in files:
        name = _safe_name(file.filename or "")
        ext = Path(name).suffix.lower()
        try:
            if ext not in ALLOWED_TYPES:
                raise _Rejected(
                    LEGACY_HINTS.get(
                        ext,
                        f"Unsupported file type '{ext or 'unknown'}'. "
                        "Allowed: PDF, PPTX, DOCX, TXT.",
                    )
                )
            data = await _read_limited(file, s.max_upload_bytes)
            _validate_content(ext, data)
            outcome, doc = _store_document(name, ext, data)
        except _Rejected as exc:
            results.append({"filename": name, "status": "rejected", "error": str(exc)})
            continue

        if outcome == "accepted":
            background_tasks.add_task(document_processor.process_document, doc["id"])
        results.append({"filename": name, "status": outcome, "document": doc})
    return {"results": results}


@router.get("")
def list_documents():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM documents ORDER BY created_at DESC, id DESC"
        ).fetchall()
    return {"documents": [_doc_out(r) for r in rows]}


def _get_or_404(conn: sqlite3.Connection, doc_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return row


@router.get("/{doc_id}")
def get_document(doc_id: int):
    with get_db() as conn:
        return _doc_out(_get_or_404(conn, doc_id))


@router.get("/{doc_id}/topics")
def get_topics(doc_id: int):
    with get_db() as conn:
        row = _get_or_404(conn, doc_id)
    return {"topics": json_loads(row["topics"], [])}


@router.post("/{doc_id}/reprocess")
def reprocess_document(doc_id: int, background_tasks: BackgroundTasks):
    s = get_settings()
    with get_db() as conn:
        row = _get_or_404(conn, doc_id)
        if document_processor.is_active(doc_id):
            raise HTTPException(status_code=409, detail="This document is already being processed.")
        if not (s.upload_dir / row["stored_name"]).exists():
            raise HTTPException(
                status_code=410, detail="The stored file is missing. Please upload it again."
            )
        conn.execute(
            "UPDATE documents SET status = 'processing', error_message = NULL, "
            "chunk_count = 0 WHERE id = ?",
            (doc_id,),
        )
        row = _get_or_404(conn, doc_id)
    background_tasks.add_task(document_processor.process_document, doc_id)
    return _doc_out(row)


@router.delete("/{doc_id}")
async def delete_document(doc_id: int):
    s = get_settings()
    with get_db() as conn:
        row = _get_or_404(conn, doc_id)
    if document_processor.is_active(doc_id):
        raise HTTPException(
            status_code=409,
            detail="This document is still processing. Try again in a moment.",
        )

    await vector_store.delete_document(doc_id)
    (s.upload_dir / row["stored_name"]).unlink(missing_ok=True)
    with get_db() as conn:
        # Saved questions and flashcards are kept (their document link is cleared).
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        log_activity(conn, "delete", f"Deleted document {row['original_name']}")
    return {"deleted": doc_id}