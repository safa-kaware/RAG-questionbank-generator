"""Test Ollama + both models independently, without starting the web server.

Run from the backend folder:  python check_ollama.py
"""

import asyncio
import time

from app.config import get_settings
from app.services import ollama_client
from app.services.ollama_client import OllamaError


async def main() -> None:
    s = get_settings()
    print(f"Ollama URL      : {s.ollama_base_url}")
    print(f"LLM model       : {s.llm_model}")
    print(f"Embedding model : {s.embed_model}")
    print("-" * 50)

    status = await ollama_client.get_status()
    if not status["running"]:
        print("[FAIL] Ollama is not reachable.")
        print(status["error"])
        return
    print(f"[OK] Ollama is running (version {status['version']})")
    print(f"     Installed models: {', '.join(status['installed_models'])}")
    if status["error"]:
        print(f"[WARN] {status['error']}")

    try:
        start = time.time()
        vectors = await ollama_client.embed(["hello world", "retrieval augmented generation"])
        print(
            f"[OK] Embeddings work: {len(vectors)} vectors of size "
            f"{len(vectors[0])} ({time.time() - start:.1f}s)"
        )
    except OllamaError as exc:
        print(f"[FAIL] Embeddings: {exc}")

    try:
        start = time.time()
        reply = await ollama_client.chat(
            [{"role": "user", "content": "Reply with exactly one short sentence: what is RAG?"}],
            num_predict=60,
        )
        print(f"[OK] LLM works ({time.time() - start:.1f}s): {reply}")
    except OllamaError as exc:
        print(f"[FAIL] LLM: {exc}")


if __name__ == "__main__":
    asyncio.run(main())