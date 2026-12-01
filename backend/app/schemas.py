"""Shared type definitions for request validation."""

from typing import Literal

QuestionType = Literal[
    "mcq", "short", "long", "true_false", "fill_blank", "important", "flashcard"
]
Difficulty = Literal["easy", "medium", "hard"]
FlashcardStatus = Literal["new", "understood", "revision"]