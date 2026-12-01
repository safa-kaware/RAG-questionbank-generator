"""Async client for the local Ollama server, with clear error handling."""

import logging
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger("documind.ollama")


class OllamaError(Exception):
    """Base class. `status_code` is the HTTP status the API returns."""

    status_code = 502


class OllamaUnavailableError(OllamaError):
    status_code = 503


class OllamaModelMissingError(OllamaError):
    status_code = 503


def has_model(installed: list[str], wanted: str) -> bool:
    """True if `wanted` is installed ('nomic-embed-text' matches ':latest')."""
    wanted = wanted.strip()
    for name in installed:
        if name == wanted:
            return True
        if ":" not in wanted and name == f"{wanted}:latest":
            return True
    return False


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


async def get_status() -> dict[str, Any]:
    """Never raises. Reports whether Ollama and the configured models are ready."""
    s = get_settings()
    status: dict[str, Any] = {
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


async def embed(texts: list[str]) -> list[list[float]]:
    """Return one embedding vector per input text."""
    if not texts:
        return []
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


async def chat(
    messages: list[dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float | None = None,
    num_predict: int | None = None,
) -> str:
    """Send chat messages to the local LLM and return the reply text."""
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