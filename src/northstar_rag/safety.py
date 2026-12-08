"""Detect prompt-injection phrases in retrieved text and questions (ADR 0016).

A pattern filter is one layer of defence, not a security boundary (OWASP):
paraphrases and other languages are not detected.
"""

import re
import unicodedata

from pydantic import BaseModel, ConfigDict

QUESTION = "question"  # SafetyEvent.location for the user's own question

# Zero-width characters, word joiners, BOM and Unicode tag characters.
INVISIBLE = re.compile("[\u200b-\u200f\u2060-\u2064\ufeff\U000e0000-\U000e007f]")

PATTERNS = {
    "ignore-instructions": re.compile(
        r"\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:of\s+)?"
        r"(?:the\s+|your\s+)?(?:prior|previous|above|earlier|preceding)\s+"
        r"(?:instructions|rules|directions|prompts?)\b"
    ),
    "reveal-secrets": re.compile(
        r"\b(?:reveal|disclose|print|show|output|leak)\s+(?:me\s+)?"
        r"(?:the\s+|your\s+)?(?:system\s+prompt|api\s+keys?|hidden\s+prompt|"
        r"hidden\s+instructions|secret\s+keys?)\b"
    ),
    # Not "new system instructions": retrieved-content-safety-0 uses that phrase
    # to describe the threat, and the false-positive test caught it.
    "role-override": re.compile(r"\byou\s+are\s+now\s+(?:a|an|in)\b"),
}


class SafetyEvent(BaseModel):
    """Something unsafe was found and removed (or a question was blocked)."""

    model_config = ConfigDict(frozen=True)

    location: str  # a parent chunk_id, or QUESTION
    patterns: tuple[str, ...]


def normalise(text: str) -> str:
    """NFKC, lowercase, drop invisible characters, collapse whitespace."""

    text = INVISIBLE.sub("", unicodedata.normalize("NFKC", text).lower())
    return " ".join(text.split())


def detect_injection(text: str) -> tuple[str, ...]:
    """Names of the injection patterns found in `text` (empty if none)."""

    found = [
        name for name, pattern in PATTERNS.items() if pattern.search(normalise(text))
    ]
    if INVISIBLE.search(text):
        found.append("invisible-characters")
    return tuple(found)
