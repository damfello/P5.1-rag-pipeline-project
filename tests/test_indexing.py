"""Tests for building an index per configuration and the `index` command.

The embedder is HashEmbedder: no model is downloaded.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from click.testing import CliRunner

from northstar_rag import cli
from northstar_rag.embeddings import HashEmbedder
from northstar_rag.indexing import Strategy, build_index
from northstar_rag.store import VectorStore

KNOWLEDGE_BASE = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"


@pytest.fixture
def store() -> Iterator[VectorStore]:
    vector_store = VectorStore()
    yield vector_store
    vector_store.close()


def test_paragraph_index(store: VectorStore) -> None:
    built = build_index(
        store, HashEmbedder(), Strategy.PARAGRAPH, KNOWLEDGE_BASE, "hash"
    )
    summary = built.summary
    assert summary.collection == "paragraph__hash"
    assert summary.documents == 10
    assert summary.indexed_chunks == summary.stored_points == 22
    assert sum(summary.chunks_per_document.values()) == 22
    assert summary.sample.parent_id == summary.sample.chunk_id
    assert len(built.parents) == 22  # parents are the paragraph chunks


def test_small_to_big_index_searches_sentences(store: VectorStore) -> None:
    built = build_index(
        store, HashEmbedder(), Strategy.SMALL_TO_BIG, KNOWLEDGE_BASE, "hash"
    )
    summary = built.summary
    assert summary.collection == "small_to_big__hash"
    assert summary.indexed_chunks == summary.stored_points == 45
    assert summary.sample.parent_id != summary.sample.chunk_id  # a sentence
    assert summary.sample.parent_id in built.parents  # ...that points to a parent
    assert len(built.parents) == 22


# --- Command line --------------------------------------------------------


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch) -> CliRunner:
    monkeypatch.setattr(cli, "make_embedder", lambda model_key: HashEmbedder())
    return CliRunner()


def test_index_command_prints_configuration_and_summary(runner: CliRunner) -> None:
    result = runner.invoke(cli.main, ["index", "--source", str(KNOWLEDGE_BASE)])
    assert result.exit_code == 0, result.output
    assert "collection : paragraph__minilm" in result.output
    assert "22 indexed, 22 stored in Qdrant" in result.output
    assert "billing-refunds" in result.output
    assert '"chunk_id": "account-mfa-0"' in result.output


def test_index_command_accepts_strategy_and_model(runner: CliRunner) -> None:
    args = ["index", "--model", "embeddinggemma", "--strategy", "small_to_big"]
    result = runner.invoke(cli.main, [*args, "--source", str(KNOWLEDGE_BASE)])
    assert result.exit_code == 0, result.output
    assert "collection : small_to_big__embeddinggemma" in result.output
    assert "45 indexed, 45 stored in Qdrant" in result.output


def test_index_command_rejects_unknown_model(runner: CliRunner) -> None:
    result = runner.invoke(cli.main, ["index", "--model", "gemini"])
    assert result.exit_code == 2  # click usage error
    assert "Invalid value for '--model'" in result.output
