"""Tests for retrieval: k contexts from k × 5 candidates (ADR 0012)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from click.testing import CliRunner

from northstar_rag import cli
from northstar_rag.embeddings import HashEmbedder, Vectors
from northstar_rag.indexing import BuiltIndex, Strategy, build_index
from northstar_rag.retrieval import CANDIDATE_FACTOR, Retriever
from northstar_rag.store import SearchHit, VectorStore

KNOWLEDGE_BASE = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
PASSWORD_QUESTION = "How quickly does a password reset link expire?"


@pytest.fixture
def store() -> Iterator[VectorStore]:
    vector_store = VectorStore()
    yield vector_store
    vector_store.close()


def retriever_for(store: VectorStore, strategy: Strategy) -> Retriever:
    embedder = HashEmbedder()
    built = build_index(store, embedder, strategy, KNOWLEDGE_BASE, "hash")
    return Retriever(store, embedder, built)


# --- With the real store (HashEmbedder vectors) ---------------------------


def test_paragraph_retrieval_returns_k_ranked_contexts(store: VectorStore) -> None:
    retriever = retriever_for(store, Strategy.PARAGRAPH)
    contexts = retriever.retrieve(PASSWORD_QUESTION).contexts
    assert [c.rank for c in contexts] == [1, 2, 3]
    assert contexts[0].parent.document_id == "account-password"
    assert [c.score for c in contexts] == sorted(
        (c.score for c in contexts), reverse=True
    )
    # A paragraph is its own search unit.
    assert all(c.matched_chunk_id == c.parent.chunk_id for c in contexts)


def test_small_to_big_returns_distinct_parent_paragraphs(store: VectorStore) -> None:
    contexts = (
        retriever_for(store, Strategy.SMALL_TO_BIG)
        .retrieve(PASSWORD_QUESTION, k=3)
        .contexts
    )
    parent_ids = [c.parent.chunk_id for c in contexts]
    assert len(parent_ids) == len(set(parent_ids)) == 3
    for context in contexts:
        # A paragraph (its own parent), not a sentence.
        assert context.parent.parent_id == context.parent.chunk_id
        assert context.matched_chunk_id.startswith(f"{context.parent.chunk_id}-s")


# --- The rules, with a stub store returning fixed hits --------------------


class StubStore:
    """Returns predetermined hits and records the requested limit."""

    def __init__(self, hits: list[SearchHit]) -> None:
        self.hits = hits
        self.limits: list[int] = []

    def search(
        self, collection: str, query_vector: Vectors, limit: int
    ) -> list[SearchHit]:
        self.limits.append(limit)
        return self.hits[:limit]


@pytest.fixture
def small_to_big_index(store: VectorStore) -> BuiltIndex:
    return build_index(
        store, HashEmbedder(), Strategy.SMALL_TO_BIG, KNOWLEDGE_BASE, "hash"
    )


def sentence_hit(index: BuiltIndex, sentence_id: str, score: float) -> SearchHit:
    parent_id = sentence_id.rsplit("-s", 1)[0]
    parent = index.parents[parent_id]
    sentence = parent.model_copy(
        update={"chunk_id": sentence_id, "parent_id": parent_id}
    )
    return SearchHit(chunk=sentence, score=score)


def test_repeated_parents_are_dropped_and_keep_their_best_score(
    small_to_big_index: BuiltIndex,
) -> None:
    hits = [
        sentence_hit(small_to_big_index, "billing-refunds-0-s1", 0.71),
        sentence_hit(small_to_big_index, "billing-refunds-0-s0", 0.65),  # repeat
        sentence_hit(small_to_big_index, "invoice-corrections-1-s1", 0.60),
        sentence_hit(small_to_big_index, "billing-refunds-1-s0", 0.58),
        sentence_hit(small_to_big_index, "account-mfa-0-s0", 0.40),
    ]
    stub = StubStore(hits)
    contexts = (
        Retriever(stub, HashEmbedder(), small_to_big_index)
        .retrieve("duplicate charge", k=3)
        .contexts
    )
    assert [(c.parent.chunk_id, c.score, c.matched_chunk_id) for c in contexts] == [
        ("billing-refunds-0", 0.71, "billing-refunds-0-s1"),
        ("invoice-corrections-1", 0.60, "invoice-corrections-1-s1"),
        ("billing-refunds-1", 0.58, "billing-refunds-1-s0"),
    ]
    assert stub.limits == [3 * CANDIDATE_FACTOR]  # k × 5 candidates requested


def test_fewer_parents_than_k_are_returned_without_padding(
    small_to_big_index: BuiltIndex,
) -> None:
    hits = [
        sentence_hit(small_to_big_index, "billing-refunds-0-s0", 0.7),
        sentence_hit(small_to_big_index, "billing-refunds-0-s1", 0.6),
    ]
    retriever = Retriever(StubStore(hits), HashEmbedder(), small_to_big_index)
    assert len(retriever.retrieve("refund", k=3).contexts) == 1


def test_invalid_requests_are_rejected(small_to_big_index: BuiltIndex) -> None:
    retriever = Retriever(StubStore([]), HashEmbedder(), small_to_big_index)
    with pytest.raises(ValueError, match="k must be"):
        retriever.retrieve("refund", k=0)
    with pytest.raises(ValueError, match="empty"):
        retriever.retrieve("   ")


# --- Command line --------------------------------------------------------


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch) -> CliRunner:
    monkeypatch.setattr(cli, "make_embedder", lambda model_key: HashEmbedder())
    return CliRunner()


def test_search_command_prints_ranked_contexts(runner: CliRunner) -> None:
    args = ["search", PASSWORD_QUESTION, "--strategy", "small_to_big"]
    result = runner.invoke(cli.main, [*args, "--source", str(KNOWLEDGE_BASE)])
    assert result.exit_code == 0, result.output
    assert "k=3 | candidates=15 | contexts returned: 3" in result.output
    assert "1. account-password-" in result.output
    assert "(matched account-password-" in result.output


def test_search_command_rejects_empty_question(runner: CliRunner) -> None:
    result = runner.invoke(cli.main, ["search", "  "])
    assert result.exit_code == 2
    assert "the question is empty" in result.output
