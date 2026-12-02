"""Test the Groq settings before deploying. Run from the backend folder:  python check_groq.py"""

import asyncio
import json
import time

from app.config import get_settings
from app.services import ollama_client
from app.services.ollama_client import OllamaError


async def main() -> None:
    s = get_settings()
    if s.llm_provider.strip().lower() != "groq":
        print('[FAIL] LLM_PROVIDER is not "groq". Set the environment variables first.')
        return
    print(f"LLM model : {s.llm_model}")
    print(f"Retrieval : {s.embed_mode}")
    print("-" * 50)

    status = await ollama_client.get_status()
    if not status["running"]:
        print("[FAIL]", status["error"])
        return
    print("[OK] Groq API reachable and key accepted")
    if status["error"]:
        print("[WARN]", status["error"])
        print("       Models on your account:", ", ".join(status["installed_models"]))

    try:
        start = time.time()
        reply = await ollama_client.chat(
            [{"role": "user", "content": "Reply with exactly one short sentence: what is RAG?"}]
        )
        print(f"[OK] Chat works ({time.time() - start:.1f}s): {reply}")
    except OllamaError as exc:
        print(f"[FAIL] Chat: {exc}")
        return

    try:
        start = time.time()
        reply = await ollama_client.chat(
            [
                {"role": "system", "content": "Return ONLY valid JSON."},
                {"role": "user", "content": 'Return JSON like {"questions": [{"question": "...", "answer": "..."}]} with 1 question about RAG.'},
            ],
            json_mode=True,
        )
        json.loads(reply)
        print(f"[OK] JSON mode works ({time.time() - start:.1f}s)")
    except (OllamaError, ValueError) as exc:
        print(f"[FAIL] JSON mode: {exc}")


if __name__ == "__main__":
    asyncio.run(main())