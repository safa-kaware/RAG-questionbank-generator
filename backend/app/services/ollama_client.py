"""Client for the AI provider: local Ollama (default) or the free Groq API.

The module keeps its original name so the rest of the app (RAG, question
generation, document processing) does not need to change.
"""

import asyncio
import logging
import re
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger("documind.ollama")

# Reasoning models (e.g. openai/gpt-oss-*) spend part of the output budget on hidden thinking.
GROQ_REASONING_HEADROOM = 1000


class OllamaError(Exception):
    """Base class. `status_code` is the HTTP status the API returns."""

    status_code = 502


class OllamaUnavailableError(OllamaError):
    status_code = 503


class OllamaModelMissingError(OllamaError):
    status_code = 503


class ProviderRateLimitError(OllamaError):
    status_code = 429


def _use_groq() -> bool:
    return get_settings().llm_provider.strip().lower() == "groq"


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


# ======================================================================== Groq
_NON_CHAT_MARKERS = ("whisper", "guard", "tts", "embed", "playai", "orpheus", "transcribe")
_REASONING_MARKERS = ("gpt-oss", "qwen3", "qwq", "deepseek-r1")


def _is_reasoning_model(name: str) -> bool:
    lowered = name.lower()
    return any(marker in lowered for marker in _REASONING_MARKERS)


async def _groq_request(
    method: str,
    path: str,
    *,
    json: dict[str, Any] | None = None,
    timeout: float | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    s = get_settings()
    if not s.groq_api_key:
        raise OllamaUnavailableError(
            "GROQ_API_KEY is not set. Create a free key at console.groq.com and add it "
            "to the server's environment variables."
        )

    base = s.groq_base_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {s.groq_api_key}",
        "Content-Type": "application/json",
        "User-Agent": "DocuMindAI/1.0",
    }
    attempts = 3
    response: httpx.Response | None = None
    wait_hint = 0.0
    for attempt in range(attempts):
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(timeout or s.ollama_timeout_seconds, connect=10.0)
            ) as client:
                response = await client.request(method, base + path, json=json, headers=headers)
        except httpx.TimeoutException:
            raise OllamaError("The AI provider took too long to respond. Please try again.")
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(f"Cannot reach the Groq API: {exc}")

        if response.status_code in (429, 503) and attempt < attempts - 1:
            try:
                wait_hint = float(response.headers.get("retry-after", ""))
            except ValueError:
                wait_hint = 3.0 * (attempt + 1)
            await asyncio.sleep(min(max(wait_hint, 1.0), 25.0))
            continue
        break

    assert response is not None
    status = response.status_code
    if status == 429:
        try:
            wait_hint = float(response.headers.get("retry-after", ""))
        except ValueError:
            wait_hint = 0.0
        wait_text = (
            f" Please wait about {int(wait_hint) + 1} seconds and try again."
            if wait_hint
            else " Please wait a minute and try again."
        )
        raise ProviderRateLimitError(
            "The free Groq limit was reached for now." + wait_text
            + " (Daily limits reset every 24 hours, and each model has its own limit, "
            "so you can switch models in Settings.)"
        )
    if status == 401:
        raise OllamaError("The Groq API key was rejected. Check GROQ_API_KEY in the server settings.")
    if status == 413:
        raise OllamaError("That request is too large for the free Groq limits. Try a shorter question.")

    if status >= 400:
        error: dict[str, Any] = {}
        try:
            error = (response.json().get("error") or {}) or {}
        except ValueError:
            pass
        # JSON mode rejects invalid/truncated JSON but returns what was written: keep it.
        if error.get("code") == "json_validate_failed" and error.get("failed_generation"):
            return {"_failed_generation": error["failed_generation"]}
        if status == 404 or error.get("code") in ("model_not_found", "model_decommissioned"):
            raise OllamaModelMissingError(
                f"Groq model '{model or 'requested'}' is not available. "
                "Choose another model in Settings or change LLM_MODEL."
            )
        detail = error.get("message") or response.text
        raise OllamaError(f"Groq API error ({status}): {detail}")

    try:
        return response.json()
    except ValueError:
        raise OllamaError("The Groq API returned an unreadable response.")


async def _groq_status() -> dict[str, Any]:
    s = get_settings()
    keyword = s.embed_mode == "keyword"
    status: dict[str, Any] = {
        "provider": "groq",
        "running": False,
        "base_url": "Groq cloud API (free tier)",
        "version": None,
        "llm_model": s.llm_model,
        "embed_model": "keyword search" if keyword else s.embed_model,
        "llm_available": False,
        "embed_available": keyword,
        "installed_models": [],
        "error": None,
    }
    try:
        data = await _groq_request("GET", "/models", timeout=15)
    except OllamaError as exc:
        status["error"] = str(exc)
        return status

    status["running"] = True
    ids = sorted(
        m.get("id", "")
        for m in data.get("data", [])
        if m.get("id") and not any(x in m["id"].lower() for x in _NON_CHAT_MARKERS)
    )
    status["installed_models"] = ids
    status["llm_available"] = s.llm_model in ids if ids else True
    if not status["llm_available"]:
        status["error"] = (
            f"Model '{s.llm_model}' is not available on your Groq account. "
            f"Available: {', '.join(ids)}"
        )
    return status


def _clean_reply(text: str) -> str:
    """Remove <think>...</think> blocks that some reasoning models include in the reply."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


async def _groq_chat(
    messages: list[dict[str, str]],
    *,
    json_mode: bool,
    temperature: float | None,
    num_predict: int | None,
) -> str:
    s = get_settings()
    model = s.llm_model
    reasoning = _is_reasoning_model(model)

    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": s.llm_temperature if temperature is None else temperature,
        "stream": False,
    }
    if num_predict:
        body["max_completion_tokens"] = num_predict + (GROQ_REASONING_HEADROOM if reasoning else 0)
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if "gpt-oss" in model.lower():
        body["reasoning_effort"] = "low"  # keeps answers fast and leaves room for the output

    try:
        data = await _groq_request("POST", "/chat/completions", json=body, model=model)
    except OllamaError as exc:
        # If the model rejects the reasoning setting, retry once without it.
        if "reasoning_effort" in body and "reasoning" in str(exc).lower():
            body.pop("reasoning_effort")
            data = await _groq_request("POST", "/chat/completions", json=body, model=model)
        else:
            raise

    if "_failed_generation" in data:
        return _clean_reply(str(data["_failed_generation"]))
    choices = data.get("choices") or []
    if not choices:
        raise OllamaError("The AI provider returned no answer.")
    content = _clean_reply(((choices[0].get("message") or {}).get("content")) or "")
    if not content and choices[0].get("finish_reason") == "length":
        raise OllamaError(
            "The model ran out of output space before answering. Please try again "
            "or ask for fewer questions at once."
        )
    return content


# ============================================================ public interface
async def get_status() -> dict[str, Any]:
    """Never raises. Reports whether the AI provider and models are ready."""
    if _use_groq():
        return await _groq_status()
    return await _ollama_status()


async def embed(texts: list[str], task: str = "document") -> list[list[float]]:
    """Return one embedding vector per input text (empty vectors in keyword mode)."""
    if not texts:
        return []
    if get_settings().embed_mode == "keyword":
        return [[] for _ in texts]
    return await _ollama_embed(texts)


async def chat(
    messages: list[dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float | None = None,
    num_predict: int | None = None,
) -> str:
    """Send chat messages to the language model and return the reply text."""
    if _use_groq():
        return await _groq_chat(
            messages, json_mode=json_mode, temperature=temperature, num_predict=num_predict
        )
    return await _ollama_chat(
        messages, json_mode=json_mode, temperature=temperature, num_predict=num_predict
    )