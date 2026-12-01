"""Health check and settings endpoints."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import database
from app.config import get_settings
from app.services import ollama_client
from app.services.ollama_client import OllamaUnavailableError

router = APIRouter(prefix="/api", tags=["settings"])

APP_NAME = "DocuMind AI"
APP_VERSION = "1.0.0"


@router.get("/health")
def health():
    with database.get_db() as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    return {
        "status": "ok",
        "app": APP_NAME,
        "version": APP_VERSION,
        "database_tables": [r["name"] for r in rows],
    }


@router.get("/settings")
async def get_app_settings():
    s = get_settings()
    return {
        "app": {"name": APP_NAME, "version": APP_VERSION},
        "ollama": await ollama_client.get_status(),
        "config": {
            "llm_num_ctx": s.llm_num_ctx,
            "llm_temperature": s.llm_temperature,
            "chunk_size": s.chunk_size,
            "chunk_overlap": s.chunk_overlap,
            "top_k": s.top_k,
            "max_upload_mb": s.max_upload_mb,
        },
    }


class LLMModelUpdate(BaseModel):
    llm_model: str = Field(min_length=1, max_length=100)


@router.put("/settings/llm-model")
async def update_llm_model(body: LLMModelUpdate):
    """Switch the language model at runtime."""
    name = body.llm_model.strip()
    s = get_settings()

    if s.llm_provider.strip().lower() == "ollama":
        status = await ollama_client.get_status()
        if not status["running"]:
            raise OllamaUnavailableError(status["error"] or "Ollama is not running.")
        if not ollama_client.has_model(status["installed_models"], name):
            raise HTTPException(
                status_code=400,
                detail=f"Model '{name}' is not installed. Run: ollama pull {name}",
            )

    s.llm_model = name
    database.set_setting("llm_model", name)
    return {"llm_model": name}