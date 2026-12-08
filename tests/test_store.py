"""Tests for the Qdrant vector store (ADR 0009, ADR 0010).

Vectors come from HashEmbedder (lexical, no download), so these tests check
storage and search mechanics, not semantic quality.
"""

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from northstar_rag.embeddings import HashEmbedder
from northstar_rag.ingestion import (
    Chunk,
    chunk_documents,
    load_documents,
    sentence_chunks,
)
from northstar_rag.store import VectorStore, collection_name

KNOWLEDGE_BASE = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
PARAGRAPHS = collection_name("paragraph", "hash")


def paragraphs() -> list[Chunk]:
    return chunk_documents(load_documents(KNOWLEDGE_BASE))


@pytest.fixture
def store() -> Iterator[VectorStore]:
    vector_store = VectorStore()
    yield vector_store
    vector_store.close()


@pytest.fixture
def embedder() -> HashEmbedder:
    return HashEmbedder()


def build_paragraphs(store: VectorStore, embedder: HashEmbedder) -> list[Chunk]:
    chunks = paragraphs()
    store.build(PARAGRAPHS, chunks, embedder.embed_documents(chunks))
    return chunks


def test_collection_names_identify_strategy_and_model() -> None:
    assert collection_name("small_to_big", "embeddinggemma") == (
        "small_to_big__embeddinggemma"
    )


def test_build_indexes_every_chunk(store: VectorStore, embedder: HashEmbedder) -> None:
    build_paragraphs(store, embedder)
    assert store.count(PARAGRAPHS) == 22


def test_search_returns_best_first_with_full_metadata(
    store: VectorStore, embedder: HashEmbedder
) -> None:
    chunks = {c.chunk_id: c for c in build_paragraphs(store, embedder)}
    query = embedder.embed_query("How quickly does a password reset link expire?")
    hits = store.search(PARAGRAPHS, query, limit=3)

    assert len(hits) == 3
    assert hits[0].chunk.document_id == "account-password"
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)
    # Metadata survives the round trip: same chunk_id, title, position, parent_id.
    assert all(hit.chunk == chunks[hit.chunk.chunk_id] for hit in hits)


def test_rebuild_replaces_the_collection(
    store: VectorStore, embedder: HashEmbedder
) -> None:
    chunks = build_paragraphs(store, embedder)
    fewer = chunks[:3]
    store.build(PARAGRAPHS, fewer, embedder.embed_documents(fewer))
    assert store.count(PARAGRAPHS) == 3  # no stale chunks from the first build


def test_collections_are_independent(
    store: VectorStore, embedder: HashEmbedder
) -> None:
    parents = build_paragraphs(store, embedder)
    sentences = sentence_chunks(parents)
    sentence_collection = collection_name("small_to_big", "hash")
    store.build(sentence_collection, sentences, embedder.embed_documents(sentences))
    assert store.count(PARAGRAPHS) == 22
    assert store.count(sentence_collection) == 45


def test_invalid_builds_are_rejected(
    store: VectorStore, embedder: HashEmbedder
) -> None:
    chunks = paragraphs()
    vectors = embedder.embed_documents(chunks)
    with pytest.raises(ValueError, match="empty"):
        store.build(PARAGRAPHS, [], vectors[:0])
    with pytest.raises(ValueError, match="one vector per chunk"):
        store.build(PARAGRAPHS, chunks, vectors[:-1])
    with pytest.raises(ValueError, match="unique"):
        store.build(PARAGRAPHS, [chunks[0], chunks[0]], vectors[:2])
    broken = vectors.copy()
    broken[0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        store.build(PARAGRAPHS, chunks, broken)


def test_search_limit_must_be_positive(
    store: VectorStore, embedder: HashEmbedder
) -> None:
    build_paragraphs(store, embedder)
    with pytest.raises(ValueError, match="limit"):
        store.search(PARAGRAPHS, embedder.embed_query("refund"), limit=0)
