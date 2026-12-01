"""Embedding helpers (adds the task prefixes nomic-embed-text expects)."""

from app.config import get_settings
from app.services import ollama_client


def _uses_prefixes() -> bool:
    return "nomic" in get_settings().embed_model.lower()


async def embed_documents(texts: list[str]) -> list[list[float]]:
    if _uses_prefixes():
        texts = [f"search_document: {t}" for t in texts]
    return await ollama_client.embed(texts, task="document")


async def embed_query(text: str) -> list[float]:
    if _uses_prefixes():
        text = f"search_query: {text}"
    vectors = await ollama_client.embed([text], task="query")
    return vectors[0]