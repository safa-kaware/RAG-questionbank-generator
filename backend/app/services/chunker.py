"""Split page text into overlapping, sentence-aware chunks."""

import re
from dataclasses import dataclass

from app.services.document_parser import Page

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
MIN_CHUNK_CHARS = 10


@dataclass
class Chunk:
    index: int
    text: str
    page: int
    label: str
    section: str

    @property
    def embed_text(self) -> str:
        """Text sent to the embedding model (heading adds context)."""
        return f"{self.section}\n{self.text}" if self.section else self.text


def _hard_split(text: str, size: int) -> list[str]:
    words = text.split()
    parts: list[str] = []
    current: list[str] = []
    length = 0
    for word in words:
        if current and length + len(word) + 1 > size:
            parts.append(" ".join(current))
            current, length = [], 0
        current.append(word)
        length += len(word) + 1
    if current:
        parts.append(" ".join(current))
    return parts


def _units(text: str, size: int) -> list[str]:
    units: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if len(para) <= size:
            units.append(para)
            continue
        for sentence in _SENTENCE_RE.split(para):
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) <= size:
                units.append(sentence)
            else:
                units.extend(_hard_split(sentence, size))
    return units


def split_text(text: str, size: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for unit in _units(text, size):
        add = len(unit) + (1 if current else 0)
        if current and length + add > size:
            chunks.append("\n".join(current))
            tail: list[str] = []
            tail_len = 0
            for previous in reversed(current):
                if tail_len + len(previous) > overlap:
                    break
                tail.insert(0, previous)
                tail_len += len(previous) + 1
            current = tail
            length = sum(len(u) for u in current) + max(len(current) - 1, 0)
            add = len(unit) + (1 if current else 0)
        current.append(unit)
        length += add
    if current:
        chunks.append("\n".join(current))
    return [c for c in chunks if len(c.strip()) >= MIN_CHUNK_CHARS]


def chunk_pages(pages: list[Page], size: int, overlap: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        for piece in split_text(page.text, size, overlap):
            chunks.append(
                Chunk(
                    index=len(chunks),
                    text=piece,
                    page=page.number,
                    label=page.label,
                    section=page.section,
                )
            )
    return chunks