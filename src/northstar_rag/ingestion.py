"""Load the Markdown knowledge base and split it into citable chunks.

See ADR 0003 (paragraph chunks), ADR 0004 (contract), ADR 0005 (small-to-big
sentence chunks) and ADR 0006 (sentence splitting).
"""

import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

MAX_WORDS = 100
OVERLAP_WORDS = 20

# Citation IDs come from file names and must parse inside `[...]`.
DOCUMENT_ID_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
# A paragraph ends at a blank line (possibly containing spaces).
PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
# A sentence ends at . ? or ! followed by whitespace (no abbreviation handling).
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")


class Document(BaseModel):
    """One approved Markdown source."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)


class Chunk(BaseModel):
    """One retrievable passage with the metadata needed to cite it."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    chunk_id: str = Field(min_length=1)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    title: str = Field(min_length=1)
    position: int = Field(ge=0)
    text: str = Field(min_length=1)
    # Context unit passed to generation: itself for a paragraph chunk,
    # the containing paragraph chunk for a sentence chunk (ADR 0005).
    parent_id: str = Field(min_length=1)


def parse_document(path: Path) -> Document:
    """Read one source file: the first line must be `# Title`."""

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    if not lines or not lines[0].startswith("# "):
        raise ValueError(f"{path.name}: the first line must be a '# Title' heading")
    return Document(
        document_id=path.stem,
        title=lines[0].removeprefix("# "),
        text="\n".join(lines[1:]),
    )


def load_documents(source_dir: Path) -> list[Document]:
    """Load every Markdown file in a stable (sorted) order."""

    paths = sorted(source_dir.glob("*.md"))
    if not paths:
        raise ValueError(f"No Markdown documents found in {source_dir}")
    return [parse_document(path) for path in paths]


def split_paragraphs(text: str) -> list[str]:
    """Split on blank lines and turn editor line wrapping into spaces."""

    return [
        " ".join(block.split())
        for block in PARAGRAPH_BREAK.split(text)
        if block.strip()
    ]


def window_words(
    text: str, max_words: int = MAX_WORDS, overlap_words: int = OVERLAP_WORDS
) -> list[str]:
    """Return the text unchanged if short, else overlapping word windows."""

    if max_words <= 0 or not 0 <= overlap_words < max_words:
        raise ValueError("Use max_words > 0 and 0 <= overlap_words < max_words.")
    words = text.split()
    if len(words) <= max_words:
        return [" ".join(words)]
    step = max_words - overlap_words
    windows: list[str] = []
    for start in range(0, len(words), step):
        windows.append(" ".join(words[start : start + max_words]))
        if start + max_words >= len(words):  # this window reached the end
            break
    return windows


def chunk_documents(
    documents: list[Document],
    max_words: int = MAX_WORDS,
    overlap_words: int = OVERLAP_WORDS,
) -> list[Chunk]:
    """One chunk per paragraph; a long paragraph is replaced by its windows."""

    chunks: list[Chunk] = []
    for document in documents:
        position = 0  # restarts for every document
        for paragraph in split_paragraphs(document.text):
            for passage in window_words(paragraph, max_words, overlap_words):
                chunk_id = f"{document.document_id}-{position}"
                chunks.append(
                    Chunk(
                        chunk_id=chunk_id,
                        document_id=document.document_id,
                        title=document.title,
                        position=position,
                        text=passage,
                        parent_id=chunk_id,
                    )
                )
                position += 1
    return chunks


def split_sentences(text: str) -> list[str]:
    """Split a paragraph into sentences with a simple punctuation rule."""

    return [sentence for sentence in SENTENCE_BREAK.split(text.strip()) if sentence]


def sentence_chunks(parents: list[Chunk]) -> list[Chunk]:
    """Small-to-big search units: one chunk per sentence of each parent."""

    chunks: list[Chunk] = []
    positions: dict[str, int] = {}  # next sentence position per document
    for parent in parents:
        for index, sentence in enumerate(split_sentences(parent.text)):
            position = positions.get(parent.document_id, 0)
            chunks.append(
                Chunk(
                    chunk_id=f"{parent.chunk_id}-s{index}",
                    document_id=parent.document_id,
                    title=parent.title,
                    position=position,
                    text=sentence,
                    parent_id=parent.chunk_id,
                )
            )
            positions[parent.document_id] = position + 1
    return chunks
