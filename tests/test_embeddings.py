"""Tests for embedding templates and embedders (ADR 0007, ADR 0008).

No test downloads a model: the real embedder gets an injected fake model.
"""

import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from northstar_rag.embeddings import (
    EMBEDDING_GEMMA,
    MINILM,
    HashEmbedder,
    SentenceTransformerEmbedder,
    get_spec,
)
from northstar_rag.ingestion import (
    Chunk,
    chunk_documents,
    load_documents,
    sentence_chunks,
)

KNOWLEDGE_BASE = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"


def paragraphs() -> list[Chunk]:
    return chunk_documents(load_documents(KNOWLEDGE_BASE))


def chunk(chunk_id: str, chunks: list[Chunk]) -> Chunk:
    return next(c for c in chunks if c.chunk_id == chunk_id)


class RecordingModel:
    """Stands in for SentenceTransformer and records how it is called."""

    def __init__(self, dimension: int = 3) -> None:
        self.dimension = dimension
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def encode(self, texts: list[str], **kwargs: Any) -> np.ndarray:
        self.calls.append((list(texts), kwargs))
        return np.ones((len(texts), self.dimension), dtype=np.float64)


# --- Templates (ADR 0008) ------------------------------------------------


def test_minilm_templates() -> None:
    first = chunk("billing-refunds-0", paragraphs())
    assert MINILM.format_document(first).startswith(
        "Refunds And Duplicate Payments. Northstar refunds"
    )
    assert MINILM.format_query("  When do I get my refund?  ") == (
        "When do I get my refund?"
    )


def test_embeddinggemma_templates() -> None:
    first = chunk("billing-refunds-0", paragraphs())
    assert EMBEDDING_GEMMA.format_document(first).startswith(
        "title: Refunds And Duplicate Payments | text: Northstar refunds"
    )
    assert EMBEDDING_GEMMA.format_query("When do I get my refund?") == (
        "task: search result | query: When do I get my refund?"
    )


@pytest.mark.parametrize("spec", [MINILM, EMBEDDING_GEMMA])
def test_orphan_sentence_gets_its_topic_from_the_title(spec: Any) -> None:
    orphan = chunk("privacy-data-1-s0", sentence_chunks(paragraphs()))
    assert "personal information" not in orphan.text.lower()
    assert "Handling Personal Information" in spec.format_document(orphan)


@pytest.mark.parametrize("spec", [MINILM, EMBEDDING_GEMMA])
def test_models_are_pinned_to_an_exact_revision(spec: Any) -> None:
    # A commit hash, not a branch name: the same weights on every machine.
    assert spec.revision is not None
    assert re.fullmatch(r"[0-9a-f]{40}", spec.revision)


def test_models_are_looked_up_by_key() -> None:
    assert get_spec("minilm") is MINILM
    assert get_spec("embeddinggemma") is EMBEDDING_GEMMA
    with pytest.raises(ValueError, match="Unknown embedding model"):
        get_spec("gemini")


# --- Real embedder wrapper, with an injected fake model -------------------


def test_real_embedder_sends_formatted_text_without_hidden_prompt() -> None:
    model = RecordingModel(dimension=3)
    embedder = SentenceTransformerEmbedder(EMBEDDING_GEMMA, model=model)
    chunks = paragraphs()[:2]
    vectors = embedder.embed_documents(chunks)

    texts, options = model.calls[-1]
    assert texts == [EMBEDDING_GEMMA.format_document(c) for c in chunks]
    assert options["prompt"] == ""  # no library prompt on top of our template
    assert options["normalize_embeddings"] is True
    assert vectors.shape == (2, 3)
    assert vectors.dtype == np.float32


def test_real_embedder_probes_dimension_and_records_model_version() -> None:
    embedder = SentenceTransformerEmbedder(MINILM, model=RecordingModel(dimension=7))
    assert embedder.dimension == 7
    assert embedder.model_id == f"{MINILM.name}@{MINILM.revision}"
    assert embedder.embed_query("password reset").shape == (7,)


# --- Test embedder --------------------------------------------------------


def test_hash_embedder_is_deterministic_and_unit_length() -> None:
    embedder = HashEmbedder()
    first = embedder.embed_documents(paragraphs())
    second = embedder.embed_documents(paragraphs())
    assert first.shape == (22, embedder.dimension)
    assert np.array_equal(first, second)
    assert np.allclose(np.linalg.norm(first, axis=1), 1.0)


def test_hash_embedder_supports_a_lexical_search_smoke_test() -> None:
    chunks = paragraphs()
    embedder = HashEmbedder()
    scores = embedder.embed_documents(chunks) @ embedder.embed_query(
        "How quickly does a password reset link expire?"
    )
    assert chunks[int(np.argmax(scores))].document_id == "account-password"
