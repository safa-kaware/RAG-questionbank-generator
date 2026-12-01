"""Generate exam questions from document chunks using the local LLM."""

import json
import logging
import math
import random
import re
from typing import Any, Callable

from app.services import ollama_client, vector_store

logger = logging.getLogger("documind.questions")

GEN_CONTEXT_CHARS = 2200  # smaller prompt = faster generation
GEN_TEMPERATURE = 0.4
MAX_LIST_ITEMS = 8
ANSWER_POINTS = 10  # target number of points in long / important answers
ANSWER_MAX_WORDS = 35  # per point, including its example (raise for fuller answers)
MIN_ANSWER_POINTS = 6  # accepted minimum if the small model writes fewer


class GenerationError(Exception):
    status_code = 422


TYPE_LABELS = {
    "mcq": "multiple-choice questions",
    "short": "short-answer questions",
    "long": "long-answer questions",
    "true_false": "true/false statements",
    "fill_blank": "fill-in-the-blank sentences",
    "important": "important exam questions",
    "flashcard": "flashcards",
}

# Small batches keep the 3B model accurate and the JSON complete.
BATCH_SIZE = {
    "mcq": 3,
    "short": 4,
    "long": 1,
    "true_false": 5,
    "fill_blank": 5,
    "important": 2,
    "flashcard": 6,
}

NUM_PREDICT = {
    "mcq": 1000,
    "short": 900,
    "long": 1100,
    "true_false": 800,
    "fill_blank": 700,
    "important": 1500,
    "flashcard": 800,
}

DIFFICULTY_HINTS = {
    "easy": "Easy: test direct recall of definitions and clearly stated facts.",
    "medium": "Medium: test understanding; students must explain or distinguish ideas.",
    "hard": (
        "Hard: test application, comparison and reasoning that connects ideas, "
        "but the answer must still be fully supported by the excerpts."
    ),
}

ANSWER_STYLE = (
    f"Write the model answer as a JSON array of exactly {ANSWER_POINTS} strings. "
    "Each string is ONE point in the form: "
    "'<Short heading>: <one sentence explanation>. Example: <one short example>'. "
    f"Keep every point under {ANSWER_MAX_WORDS} words in total, including its example. "
    "Every point must contain its own example. Take examples from the excerpts when "
    "they contain one; otherwise give a short, simple illustrative example of the "
    "concept that adds no new facts, names or numbers. Cover different aspects in each "
    "point and do not repeat points. Do not write point numbers yourself."
)

TYPE_RULES = {
    "mcq": (
        "Each question must have exactly 4 answer options with exactly ONE correct "
        "answer. Wrong options must be plausible but clearly incorrect according to "
        "the excerpts. Do not use 'all of the above' or 'none of the above'. Do not "
        "put letters such as A) in front of options. Set \"correct\" to the letter "
        "(A, B, C or D) of the right option. Add a short explanation of why it is right."
    ),
    "short": (
        "Each item needs a clear question, a concise expected answer (1-3 sentences) "
        "and 2-5 important keywords."
    ),
    "long": (
        "Each item needs an exam-style question that requires a detailed answer (for "
        "example: explain, describe, compare, discuss). "
        + ANSWER_STYLE
        + " Also list 3-5 short key points a student must include."
    ),
    "true_false": (
        "Write factual statements. About half must be false: a false statement must be "
        "a small, clear distortion of a fact in the excerpts. Add a one-sentence "
        "explanation stating the correct fact."
    ),
    "fill_blank": (
        "Write one sentence from the material with an important term or phrase replaced "
        "by ________ (8 underscores). The answer is the missing word or phrase. Use "
        "only one blank per sentence."
    ),
    "important": (
        "Pick the most important and testable ideas: core concepts, definitions, "
        "processes, comparisons, advantages and disadvantages, applications. Write each "
        "as an exam question. " + ANSWER_STYLE
    ),
    "flashcard": (
        "Each flashcard has a short front (a term, concept or question) and a clear "
        "back (the definition or answer in 1-3 sentences)."
    ),
}

TYPE_SCHEMAS = {
    "mcq": '{"questions": [{"question": "...", "options": ["...", "...", "...", "..."], '
    '"correct": "A", "explanation": "...", "source": 1}]}',
    "short": '{"questions": [{"question": "...", "answer": "...", '
    '"keywords": ["...", "..."], "source": 1}]}',
    "long": '{"questions": [{"question": "...", "answer": ["Heading: explanation. '
    'Example: ...", "Heading: explanation. Example: ...", "(10 points in total)"], '
    '"key_points": ["...", "..."], "source": 1}]}',
    "true_false": '{"questions": [{"statement": "...", "answer": true, '
    '"explanation": "...", "source": 1}]}',
    "fill_blank": '{"questions": [{"question": "The ________ is ...", '
    '"answer": "...", "source": 1}]}',
    "important": '{"questions": [{"question": "...", "answer": ["Heading: explanation. '
    'Example: ...", "Heading: explanation. Example: ...", "(10 points in total)"], '
    '"source": 1}]}',
    "flashcard": '{"questions": [{"front": "...", "back": "...", "source": 1}]}',
}

SYSTEM_PROMPT = (
    "You are an exam question writer. Create questions using ONLY the study material "
    "excerpts provided by the user. Never use outside knowledge and never ask about "
    "anything the excerpts do not state. Return ONLY valid JSON, with no extra text."
)


# ------------------------------------------------------------- helpers
def _s(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _text_block(value: Any) -> str:
    """Accept a string or a list of points and return readable numbered text."""
    if isinstance(value, list):
        lines = []
        for i, item in enumerate(value, start=1):
            text = _s(item)
            if text:
                lines.append(text if re.match(r"^\d+[.)]", text) else f"{i}. {text}")
        return "\n".join(lines)
    return _s(value)


def _point_count(text: str) -> int:
    return len([line for line in text.split("\n") if line.strip()])


def _str_list(value: Any) -> list[str]:
    if isinstance(value, str):
        parts: list[Any] = re.split(r"[,\n;]+", value)
    elif isinstance(value, list):
        parts = value
    else:
        return []
    out: list[str] = []
    for part in parts:
        text = _s(part)
        if text and text not in out:
            out.append(text)
    return out[:MAX_LIST_ITEMS]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _is_duplicate(key: str, seen: set[str]) -> bool:
    if key in seen:
        return True
    head = key[:50]
    return any(other[:50] == head for other in seen)


def _strip_label(text: str) -> str:
    return re.sub(r"^\s*(?:\(?[A-Da-d][\).:])\s+", "", text).strip()


def _correct_index(correct: Any, options: list[str]) -> int | None:
    if isinstance(correct, bool):
        return None
    if isinstance(correct, int):
        return correct if 0 <= correct < len(options) else None
    text = _s(correct)
    if not text:
        return None
    lowered = text.lower()
    for i, option in enumerate(options):
        if option.lower() == lowered:
            return i
    match = re.match(r"^\(?([A-Da-d])\)?(?:[\).:]|\s|$)", text)
    if match:
        return "abcd".index(match.group(1).lower())
    return None


def _base(
    question_text: str,
    answer_text: str = "",
    explanation: str = "",
    keywords: list[str] | None = None,
    key_points: list[str] | None = None,
    options: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "question_text": question_text,
        "answer_text": answer_text,
        "explanation": explanation,
        "keywords": keywords or [],
        "key_points": key_points or [],
        "options": options or [],
    }


# ----------------------------------------------------------- validators
def _validate_mcq(item: dict) -> dict | None:
    question = _s(item.get("question"))
    raw = item.get("options")
    if isinstance(raw, dict):
        raw = list(raw.values())
    if not question or not isinstance(raw, list) or len(raw) != 4:
        return None
    options = [_strip_label(_s(o)) for o in raw]
    if any(not o for o in options):
        return None
    if len({o.lower() for o in options}) != 4:
        return None
    if any(re.search(r"\b(all|none) of the above\b", o, re.IGNORECASE) for o in options):
        return None
    index = _correct_index(item.get("correct", item.get("answer")), options)
    if index is None:
        return None

    pairs = list(enumerate(options))
    random.shuffle(pairs)
    shuffled = [
        {"label": "ABCD"[i], "text": text, "is_correct": original == index}
        for i, (original, text) in enumerate(pairs)
    ]
    return _base(
        question,
        answer_text=options[index],
        explanation=_s(item.get("explanation")),
        options=shuffled,
    )


def _validate_short(item: dict) -> dict | None:
    question = _s(item.get("question"))
    answer = _text_block(item.get("answer"))
    if not question or not answer:
        return None
    return _base(question, answer, keywords=_str_list(item.get("keywords")))


def _validate_long(item: dict) -> dict | None:
    question = _s(item.get("question"))
    answer = _text_block(item.get("answer"))
    if not question or _point_count(answer) < MIN_ANSWER_POINTS:
        return None
    return _base(question, answer, key_points=_str_list(item.get("key_points")))


def _validate_true_false(item: dict) -> dict | None:
    statement = _s(item.get("statement") or item.get("question"))
    raw = item.get("answer")
    value: bool | None = None
    if isinstance(raw, bool):
        value = raw
    elif isinstance(raw, str):
        lowered = raw.strip().lower()
        if lowered in ("true", "t", "yes"):
            value = True
        elif lowered in ("false", "f", "no"):
            value = False
    if not statement or value is None:
        return None
    options = [
        {"label": "A", "text": "True", "is_correct": value},
        {"label": "B", "text": "False", "is_correct": not value},
    ]
    return _base(
        statement,
        answer_text="True" if value else "False",
        explanation=_s(item.get("explanation")),
        options=options,
    )


def _validate_fill_blank(item: dict) -> dict | None:
    question = _s(item.get("question") or item.get("sentence"))
    answer = _s(item.get("answer"))
    if not question or not answer or "___" not in question:
        return None
    question = re.sub(r"_{3,}", "________", question)
    return _base(question, answer, explanation=_s(item.get("explanation")))


def _validate_important(item: dict) -> dict | None:
    question = _s(item.get("question"))
    answer = _text_block(item.get("answer"))
    if len(question) < 10 or _point_count(answer) < MIN_ANSWER_POINTS:
        return None
    return _base(question, answer)


def _validate_flashcard(item: dict) -> dict | None:
    front = _s(item.get("front") or item.get("question") or item.get("term"))
    back = _text_block(item.get("back") or item.get("answer") or item.get("definition"))
    if not front or not back:
        return None
    return _base(front, back)


VALIDATORS: dict[str, Callable[[dict], dict | None]] = {
    "mcq": _validate_mcq,
    "short": _validate_short,
    "long": _validate_long,
    "true_false": _validate_true_false,
    "fill_blank": _validate_fill_blank,
    "important": _validate_important,
    "flashcard": _validate_flashcard,
}


# --------------------------------------------------------- LLM plumbing
def _build_windows(chunks: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    windows: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    size = 0
    for chunk in chunks:
        length = len(chunk["text"])
        if current and size + length > GEN_CONTEXT_CHARS:
            windows.append(current)
            current, size = [], 0
        current.append(chunk)
        size += length
    if current:
        windows.append(current)
    return windows


def _build_messages(
    qtype: str,
    want: int,
    difficulty: str,
    window: list[dict[str, Any]],
    avoid: list[str],
) -> list[dict[str, str]]:
    excerpts = "\n\n".join(
        f"[{i}] ({c['doc_name']}, {c['label']})\n{c['text']}"
        for i, c in enumerate(window, start=1)
    )
    avoid_block = ""
    recent = [t[:100] for t in avoid[-6:]]
    if recent:
        avoid_block = (
            "Do not repeat or rephrase these existing questions:\n"
            + "\n".join(f"- {t}" for t in recent)
            + "\n\n"
        )
    user = (
        f"Study material excerpts:\n\n{excerpts}\n\n"
        f"Task: Write exactly {want} {TYPE_LABELS[qtype]} at {difficulty} difficulty.\n"
        f"{DIFFICULTY_HINTS[difficulty]}\n"
        f"{TYPE_RULES[qtype]}\n"
        f"Every item must include a \"source\" field holding the excerpt number "
        f"(1 to {len(window)}) it is based on.\n\n"
        f"{avoid_block}"
        f"Return ONLY JSON in exactly this shape:\n{TYPE_SCHEMAS[qtype]}"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _parse_items(reply: str) -> list[dict]:
    """Parse the model's JSON, salvaging complete items from truncated output."""
    text = re.sub(r"```(?:json)?", "", reply).strip()
    try:
        data = json.loads(text)
    except ValueError:
        data = None

    if isinstance(data, dict):
        if isinstance(data.get("questions"), list):
            return [i for i in data["questions"] if isinstance(i, dict)]
        for value in data.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return [i for i in value if isinstance(i, dict)]
        if any(key in data for key in ("question", "statement", "front")):
            return [data]
        return []
    if isinstance(data, list):
        return [i for i in data if isinstance(i, dict)]

    start = text.find("[")
    if start == -1:
        return []
    decoder = json.JSONDecoder()
    items: list[dict] = []
    pos = start + 1
    while pos < len(text):
        while pos < len(text) and text[pos] in " \n\r\t,":
            pos += 1
        if pos >= len(text) or text[pos] != "{":
            break
        try:
            obj, end = decoder.raw_decode(text, pos)
        except ValueError:
            break
        if isinstance(obj, dict):
            items.append(obj)
        pos = end
    return items


def _attach_source(
    data: dict[str, Any],
    item: dict,
    window: list[dict[str, Any]],
    topic: str | None,
) -> None:
    match = re.search(r"\d+", _s(item.get("source")))
    index = int(match.group()) if match else 1
    chunk = window[index - 1] if 1 <= index <= len(window) else window[0]
    data["source_ref"] = f"{chunk['doc_name']}, {chunk['label']}"
    data["topic"] = topic or chunk.get("section") or "General"


# ------------------------------------------------------------ public API
async def generate_questions(
    *,
    doc_id: int,
    qtype: str,
    count: int,
    difficulty: str,
    topic: str | None = None,
    avoid: list[str] | None = None,
    fallback_to_all: bool = False,
) -> list[dict[str, Any]]:
    """Return validated question dicts. Raises GenerationError if none are usable."""
    if qtype not in VALIDATORS:
        raise GenerationError(f"Unknown question type: {qtype}")

    chunks = await vector_store.get_chunks([doc_id], section=topic, limit=400)
    if not chunks and topic:
        if fallback_to_all:
            topic = None
            chunks = await vector_store.get_chunks([doc_id], limit=400)
        else:
            raise GenerationError(f"No content was found for the topic '{topic}'.")
    if not chunks:
        raise GenerationError(
            "This document has no processed content. Try reprocessing it."
        )

    windows = _build_windows(chunks)
    random.shuffle(windows)
    batch = BATCH_SIZE[qtype]
    max_attempts = math.ceil(count / batch) + 3
    avoid_texts = list(avoid or [])
    seen = {_norm(t) for t in avoid_texts if t}
    results: list[dict[str, Any]] = []

    attempt = 0
    while len(results) < count and attempt < max_attempts:
        window = windows[attempt % len(windows)]
        attempt += 1
        want = min(batch, count - len(results))
        reply = await ollama_client.chat(
            _build_messages(qtype, want, difficulty, window, avoid_texts),
            json_mode=True,
            temperature=GEN_TEMPERATURE,
            num_predict=NUM_PREDICT[qtype],
        )
        for item in _parse_items(reply):
            data = VALIDATORS[qtype](item)
            if data is None:
                continue
            key = _norm(data["question_text"])
            if not key or _is_duplicate(key, seen):
                continue
            seen.add(key)
            avoid_texts.append(data["question_text"])
            _attach_source(data, item, window, topic)
            results.append(data)
            if len(results) >= count:
                break

    if not results:
        raise GenerationError(
            "The local model could not produce valid questions from this material. "
            "Try again, pick a different topic, or ask for fewer questions."
        )
    return results