"""Test the Gemini settings before deploying. Run from the backend folder:  python check_gemini.py"""

import asyncio
import time

from app.config import get_settings
from app.services import ollama_client
from app.services.ollama_client import OllamaError


async def main() -> None:
    s = get_settings()
    if s.llm_provider.strip().lower() != "gemini":
        print('[FAIL] LLM_PROVIDER is not "gemini". Set the environment variables first.')
        return
    print(f"LLM model       : {s.llm_model}")
    print(f"Embedding model : {s.embed_model} ({s.gemini_embed_dims} dimensions)")
    print("-" * 50)

    status = await ollama_client.get_status()
    if not status["running"]:
        print("[FAIL]", status["error"])
        return
    print("[OK] Gemini API reachable and key accepted")

    try:
        start = time.time()
        vectors = await ollama_client.embed(["hello world", "retrieval augmented generation"])
        print(f"[OK] Embeddings work: {len(vectors)} vectors of size {len(vectors[0])} ({time.time() - start:.1f}s)")
    except OllamaError as exc:
        print(f"[FAIL] Embeddings: {exc}")

    try:
        start = time.time()
        reply = await ollama_client.chat(
            [{"role": "user", "content": "Reply with exactly one short sentence: what is RAG?"}]
        )
        print(f"[OK] LLM works ({time.time() - start:.1f}s): {reply}")
    except OllamaError as exc:
        print(f"[FAIL] LLM: {exc}")


if __name__ == "__main__":
    asyncio.run(main())