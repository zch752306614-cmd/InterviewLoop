"""Normalization and hashing for question-bank deduplication."""

import hashlib


def normalize_question_text(text: str) -> str:
    """Collapse whitespace and case so trivial formatting differences dedupe."""
    return " ".join(text.split()).casefold()


def hash_question_text(text: str) -> str:
    """Return a stable SHA256 hex digest of the normalized question text."""
    return hashlib.sha256(normalize_question_text(text).encode("utf-8")).hexdigest()
