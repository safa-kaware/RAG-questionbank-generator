"""Retrieval-Augmented Generation: retrieve chunks, ask the LLM, add citations."""

import re
from typing import Any

from app.config import get_settings
from app.services import embeddings, ollama_client, vector_store

NOT_FOUND = "I could not find this information in the uploaded documents."

SYSTEM_PROMPT = (
    "You are DocuMind AI, an assistant that answers questions strictly from the "
    "document excerpts provided.\n\n"
    "Rules:\n"
    "1. Use ONLY the information inside the excerpts. Never use outside knowledge "
    "and never invent facts.\n"
    f'2. If the excerpts do not contain the answer, reply with exactly: "{NOT_FOUND}"\n'
    "3. Cite the excerpts you used by number in square brackets, like [1] or [2][3], "
    "right after the statements they support.\n"
    "4. Be clear and concise. Use short bullet points for lists or steps.\n"
    "5. Answer in the same language as the question."
)


async def retrieve(
    question: str, doc_ids: list[int], history: list[dict[str, str]]
) -> list[dict[str, Any]]:
    s = get_settings()
    query_text = question
    # Short follow-ups ("and what about its types?") borrow the previous question.
    if history and len(question.split()) < 8:
        previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        if previous:
            query_text = f"{previous} {question}"

    vector = await embeddings.embed_query(query_text)
    hits = await vector_store.query(vector, doc_ids, s.top_k, query_text=query_text)
    return [h for h in hits if h["distance"] <= s.max_distance]


def _build_context(hits: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    s = get_settings()
    blocks: list[str] = []
    used: list[dict[str, Any]] = []
    total = 0
    for hit in hits:
        block = f"[{len(used) + 1}] ({hit['doc_name']}, {hit['label']})\n{hit['text']}"
        if used and total + len(block) > s.max_context_chars:
            break
        blocks.append(block)
        used.append(hit)
        total += len(block)
    return "\n\n".join(blocks), used


def _trim(text: str, limit: int = 600) -> str:
    return text if len(text) <= limit else text[:limit] + "..."


async def answer_question(
    question: str, doc_ids: list[int], history: list[dict[str, str]]
) -> dict[str, Any]:
    hits = await retrieve(question, doc_ids, history)
    if not hits:
        return {"answer": NOT_FOUND, "sources": []}

    context, used = _build_context(hits)
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in history:
        messages.append({"role": item["role"], "content": _trim(item["content"])})
    messages.append(
        {
            "role": "user",
            "content": f"Document excerpts:\n\n{context}\n\nQuestion: {question}",
        }
    )

    reply = await ollama_client.chat(messages, temperature=0.1)
    if not reply or reply.lower().startswith("i could not find"):
        return {"answer": NOT_FOUND, "sources": []}

    cited = {int(n) for n in re.findall(r"\[(\d+)\]", reply)}
    chosen = [(i + 1, hit) for i, hit in enumerate(used) if (i + 1) in cited]
    if not chosen:
        chosen = list(enumerate(used, start=1))

    sources = [
        {
            "index": index,
            "document_id": hit["doc_id"],
            "document_name": hit["doc_name"],
            "label": hit["label"],
            "page": hit["page"],
            "section": hit["section"],
            "snippet": _trim(hit["text"], 400),
            "score": round(1 - hit["distance"], 3),
        }
        for index, hit in chosen
    ]
    return {"answer": reply, "sources": sources}