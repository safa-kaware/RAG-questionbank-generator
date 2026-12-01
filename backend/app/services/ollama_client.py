"""Client for the AI provider: local Ollama (default) or the free Gemini API.

The module keeps its original name so the rest of the app (RAG, question
generation, document processing) does not need to change.
"""

import asyncio
import logging
import math
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger("documind.ollama")

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


class OllamaError(Exception):
    """Base class. `status_code` is the HTTP status the API returns."""

    status_code = 502


class OllamaUnavailableError(OllamaError):
    status_code = 503


class OllamaModelMissingError(OllamaError):
    status_code = 503


class ProviderRateLimitError(OllamaError):
    status_code = 429


def _use_gemini() -> bool:
    return get_settings().llm_provider.strip().lower() == "gemini"


def has_model(installed: list[str], wanted: str) -> bool:
    """True if `wanted` is installed ('nomic-embed-text' matches ':latest')."""
    wanted = wanted.strip()
    for name in installed:
        if name == wanted:
            return True
        if ":" not in wanted and name == f"{wanted}:latest":
            return True
    return False


# ====================================================================== Ollama
async def _request(
    method: str,
    path: str,
    *,
    model: str | None = None,
    timeout: float | None = None,
    json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    base = settings.ollama_base_url
    timeout_value = timeout or settings.ollama_timeout_seconds
    try:
        async with httpx.AsyncClient(
            base_url=base, timeout=httpx.Timeout(timeout_value, connect=5.0)
        ) as client:
            response = await client.request(method, path, json=json)
    except (httpx.ConnectError, httpx.ConnectTimeout):
        raise OllamaUnavailableError(
            f"Cannot connect to Ollama at {base}. Make sure Ollama is running "
            "(open the Ollama app from the Start menu, or run `ollama serve`)."
        )
    except httpx.TimeoutException:
        raise OllamaError(
            "Ollama took too long to respond. The model may still be loading "
            "or the request was too large. Please try again."
        )
    except httpx.HTTPError as exc:
        raise OllamaError(f"Could not talk to Ollama: {exc}")

    if response.status_code == 404:
        name = model or "the requested model"
        raise OllamaModelMissingError(
            f"Model '{name}' was not found in Ollama. Run: ollama pull {name}"
        )
    if response.status_code >= 400:
        try:
            detail = response.json().get("error", response.text)
        except ValueError:
            detail = response.text
        raise OllamaError(f"Ollama returned an error: {detail}")

    try:
        return response.json()
    except ValueError:
        raise OllamaError("Ollama returned an unreadable response.")


async def _ollama_status() -> dict[str, Any]:
    s = get_settings()
    status: dict[str, Any] = {
        "provider": "ollama",
        "running": False,
        "base_url": s.ollama_base_url,
        "version": None,
        "llm_model": s.llm_model,
        "embed_model": s.embed_model,
        "llm_available": False,
        "embed_available": False,
        "installed_models": [],
        "error": None,
    }
    try:
        tags = await _request("GET", "/api/tags", timeout=5)
    except OllamaError as exc:
        status["error"] = str(exc)
        return status

    status["running"] = True
    names = [m.get("name", "") for m in tags.get("models", [])]
    status["installed_models"] = names
    status["llm_available"] = has_model(names, s.llm_model)
    status["embed_available"] = has_model(names, s.embed_model)

    try:
        version = await _request("GET", "/api/version", timeout=5)
        status["version"] = version.get("version")
    except OllamaError:
        pass

    problems = []
    if not status["llm_available"]:
        problems.append(f"LLM '{s.llm_model}' is not installed (ollama pull {s.llm_model})")
    if not status["embed_available"]:
        problems.append(
            f"Embedding model '{s.embed_model}' is not installed (ollama pull {s.embed_model})"
        )
    if problems:
        status["error"] = "; ".join(problems)
    return status


async def _ollama_embed(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    vectors: list[list[float]] = []
    batch_size = 16
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        payload: dict[str, Any] = {
            "model": s.embed_model,
            "input": batch,
            "keep_alive": s.llm_keep_alive,
        }
        if s.embed_on_cpu:
            # Run embeddings on the CPU so the GPU stays free for the LLM.
            payload["options"] = {"num_gpu": 0}
        data = await _request("POST", "/api/embed", model=s.embed_model, json=payload)
        embeddings = data.get("embeddings")
        if not embeddings or len(embeddings) != len(batch):
            raise OllamaError("Ollama returned an unexpected embedding response.")
        vectors.extend(embeddings)
    return vectors


async def _ollama_chat(
    messages: list[dict[str, str]],
    *,
    json_mode: bool,
    temperature: float | None,
    num_predict: int | None,
) -> str:
    s = get_settings()
    options: dict[str, Any] = {
        "num_ctx": s.llm_num_ctx,
        "temperature": s.llm_temperature if temperature is None else temperature,
    }
    if num_predict:
        options["num_predict"] = num_predict

    payload: dict[str, Any] = {
        "model": s.llm_model,
        "messages": messages,
        "stream": False,
        "options": options,
        "keep_alive": s.llm_keep_alive,
    }
    if json_mode:
        payload["format"] = "json"

    data = await _request("POST", "/api/chat", model=s.llm_model, json=payload)
    content = (data.get("message") or {}).get("content", "")
    return content.strip()


# ====================================================================== Gemini
async def _gemini_request(
    method: str,
    path: str,
    *,
    json: dict[str, Any] | None = None,
    timeout: float | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    s = get_settings()
    if not s.gemini_api_key:
        raise OllamaUnavailableError(
            "GEMINI_API_KEY is not set. Create a free key at aistudio.google.com and add it "
            "to the server's environment variables."
        )

    delays = [0, 5, 15]  # retry briefly on rate limits / temporary overload
    response: httpx.Response | None = None
    for attempt, delay in enumerate(delays):
        if delay:
            await asyncio.sleep(delay)
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(timeout or s.ollama_timeout_seconds, connect=10.0)
            ) as client:
                response = await client.request(
                    method,
                    GEMINI_BASE + path,
                    json=json,
                    headers={"x-goog-api-key": s.gemini_api_key},
                )
        except httpx.TimeoutException:
            raise OllamaError("The AI provider took too long to respond. Please try again.")
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(f"Cannot reach the Gemini API: {exc}")
        if response.status_code in (429, 503) and attempt < len(delays) - 1:
            continue
        break

    assert response is not None
    if response.status_code == 429:
        raise ProviderRateLimitError(
            "The free Gemini quota is used up for now. Wait a minute and try again "
            "(if the daily limit was reached, try again tomorrow)."
        )
    if response.status_code == 404:
        raise OllamaModelMissingError(
            f"Gemini model '{model or 'requested'}' was not found. "
            "Check LLM_MODEL / EMBED_MODEL in the server settings."
        )
    if response.status_code >= 400:
        try:
            detail = (response.json().get("error") or {}).get("message", response.text)
        except ValueError:
            detail = response.text
        raise OllamaError(f"Gemini API error ({response.status_code}): {detail}")
    try:
        return response.json()
    except ValueError:
        raise OllamaError("The Gemini API returned an unreadable response.")


async def _gemini_status() -> dict[str, Any]:
    s = get_settings()
    status: dict[str, Any] = {
        "provider": "gemini",
        "running": False,
        "base_url": "Google Gemini API (free tier)",
        "version": None,
        "llm_model": s.llm_model,
        "embed_model": s.embed_model,
        "llm_available": False,
        "embed_available": False,
        "installed_models": [],
        "error": None,
    }
    try:
        await _gemini_request("GET", "/models?pageSize=1", timeout=15)
    except OllamaError as exc:
        status["error"] = str(exc)
        return status
    status["running"] = True
    status["llm_available"] = True
    status["embed_available"] = True
    return status


async def _gemini_embed(texts: list[str], task: str) -> list[list[float]]:
    s = get_settings()
    model = s.embed_model.removeprefix("models/")
    task_type = "RETRIEVAL_QUERY" if task == "query" else "RETRIEVAL_DOCUMENT"
    vectors: list[list[float]] = []
    step = 50
    for i in range(0, len(texts), step):
        batch = texts[i : i + step]
        body = {
            "requests": [
                {
                    "model": f"models/{model}",
                    "content": {"parts": [{"text": text}]},
                    "taskType": task_type,
                    "outputDimensionality": s.gemini_embed_dims,
                }
                for text in batch
            ]
        }
        data = await _gemini_request(
            "POST", f"/models/{model}:batchEmbedContents", json=body, model=model
        )
        items = data.get("embeddings") or []
        if len(items) != len(batch):
            raise OllamaError("The Gemini API returned an unexpected embedding response.")
        for item in items:
            values = item.get("values") or []
            norm = math.sqrt(sum(v * v for v in values)) or 1.0
            vectors.append([v / norm for v in values])
    return vectors


async def _gemini_chat(
    messages: list[dict[str, str]], *, json_mode: bool, temperature: float | None
) -> str:
    s = get_settings()
    model = s.llm_model.removeprefix("models/")

    system_parts = [m["content"] for m in messages if m["role"] == "system"]
    contents: list[dict[str, Any]] = []
    for m in messages:
        if m["role"] == "system":
            continue
        role = "model" if m["role"] == "assistant" else "user"
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"][0]["text"] += "\n\n" + m["content"]
        else:
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
    while contents and contents[0]["role"] != "user":  # must start with a user turn
        contents.pop(0)

    generation: dict[str, Any] = {
        "temperature": s.llm_temperature if temperature is None else temperature
    }
    if json_mode:
        generation["responseMimeType"] = "application/json"
    # Note: no maxOutputTokens, so "thinking" models cannot cut the answer short.
    body: dict[str, Any] = {"contents": contents, "generationConfig": generation}
    if system_parts:
        body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

    data = await _gemini_request(
        "POST", f"/models/{model}:generateContent", json=body, model=model
    )
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason")
        raise OllamaError(
            "The AI provider returned no answer" + (f" (blocked: {reason})." if reason else ".")
        )
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    return text.strip()


# ============================================================ public interface
async def get_status() -> dict[str, Any]:
    """Never raises. Reports whether the AI provider and models are ready."""
    if _use_gemini():
        return await _gemini_status()
    return await _ollama_status()


async def embed(texts: list[str], task: str = "document") -> list[list[float]]:
    """Return one embedding vector per input text. task: 'document' or 'query'."""
    if not texts:
        return []
    if _use_gemini():
        return await _gemini_embed(texts, task)
    return await _ollama_embed(texts)


async def chat(
    messages: list[dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float | None = None,
    num_predict: int | None = None,
) -> str:
    """Send chat messages to the language model and return the reply text."""
    if _use_gemini():
        return await _gemini_chat(messages, json_mode=json_mode, temperature=temperature)
    return await _ollama_chat(
        messages, json_mode=json_mode, temperature=temperature, num_predict=num_predict
    )