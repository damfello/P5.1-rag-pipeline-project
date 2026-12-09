"""Tests for the frozen config and the end-to-end evaluation (ADR 0021, 0022)."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from click.testing import CliRunner
from pydantic import ValidationError

from northstar_rag import cli
from northstar_rag.cases import EvaluationCase, load_cases
from northstar_rag.config import FrozenConfig, load_frozen
from northstar_rag.embeddings import HashEmbedder
from northstar_rag.evaluation import (
    answer_relevance,
    evaluate_case,
    faithfulness,
    summarise,
)
from northstar_rag.generation import ExtractiveGenerator, GeneratedAnswer
from northstar_rag.indexing import Strategy, build_index
from northstar_rag.pipeline import AnswerStatus, RagPipeline
from northstar_rag.retrieval import RetrievedContext, Retriever
from northstar_rag.store import VectorStore

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE_BASE = ROOT / "data" / "knowledge_base"
CALIBRATION = ROOT / "data" / "evaluation" / "calibration.json"
FROZEN = ROOT / "configs" / "frozen.toml"


# --- Frozen configuration --------------------------------------------------


def test_frozen_file_holds_the_selected_system_and_baselines() -> None:
    config, sha256 = load_frozen(FROZEN)
    name, selected = config.run(None)
    assert name == "gemma-paragraph"
    assert (selected.embedding_model, selected.strategy) == (
        "embeddinggemma",
        Strategy.PARAGRAPH,
    )
    assert (selected.k, selected.min_score) == (3, 0.50)
    assert set(config.runs) == {
        "gemma-paragraph",
        "minilm-paragraph",
        "gemma-small-to-big",
    }
    # Each threshold sits inside its own calibration gap (ADR 0017 method).
    assert 0.426 < config.runs["minilm-paragraph"].min_score <= 0.503
    assert 0.404 < config.runs["gemma-small-to-big"].min_score <= 0.613
    assert len(sha256) == 64


def test_config_hash_ignores_line_endings(tmp_path: Path) -> None:
    lf = FROZEN.read_bytes().replace(b"\r\n", b"\n")
    (tmp_path / "lf.toml").write_bytes(lf)
    (tmp_path / "crlf.toml").write_bytes(lf.replace(b"\n", b"\r\n"))
    _, lf_hash = load_frozen(tmp_path / "lf.toml")
    _, crlf_hash = load_frozen(tmp_path / "crlf.toml")
    assert lf_hash == crlf_hash  # same content, same hash on Windows and Linux


def test_invalid_frozen_configs_are_rejected() -> None:
    config, _ = load_frozen(FROZEN)
    raw = config.model_dump()
    with pytest.raises(ValidationError):
        FrozenConfig.model_validate({**raw, "selected": "missing-run"})
    bad_run = {**raw["runs"]["gemma-paragraph"], "embedding_model": "gemini"}
    with pytest.raises(ValidationError):
        FrozenConfig.model_validate({**raw, "runs": {"x": bad_run}, "selected": "x"})
    with pytest.raises(ValueError, match="unknown run"):
        config.run("nope")


# --- Rubric ------------------------------------------------------------------


class FixedTextGenerator:
    name = "fixed"

    def __init__(self, text: str) -> None:
        self.text = text

    def generate(
        self, question: str, contexts: list[RetrievedContext]
    ) -> GeneratedAnswer:
        return GeneratedAnswer(
            text=self.text, citations=[], evidence=[], best_sentence_score=0.9
        )


@pytest.fixture
def retriever() -> Iterator[Retriever]:
    store = VectorStore()
    try:
        embedder = HashEmbedder()
        built = build_index(store, embedder, Strategy.PARAGRAPH, KNOWLEDGE_BASE, "h")
        yield Retriever(store, embedder, built)
    finally:
        store.close()


QUESTION = "Clients receiving 429 should wait and retry using exponential backoff"


def test_faithfulness_counts_only_sentences_copied_from_the_cited_document(
    retriever: Retriever,
) -> None:
    context = retriever.retrieve(QUESTION).contexts[0]
    real = context.parent.text.split(". ")[0].rstrip(".") + "."
    doc = context.parent.document_id
    text = f"{real} [{doc}] Refunds are instant for everyone. [{doc}]"
    output = RagPipeline(retriever, FixedTextGenerator(text), min_score=0).answer(
        QUESTION
    )
    assert output.status is AnswerStatus.ANSWERED
    assert faithfulness(output) == 0.5  # the invented sentence is not supported


def test_extractive_answers_are_fully_faithful(retriever: Retriever) -> None:
    pipeline = RagPipeline(retriever, ExtractiveGenerator(HashEmbedder()), min_score=0)
    assert faithfulness(pipeline.answer(QUESTION)) == 1.0


def test_answer_relevance_counts_required_terms(retriever: Retriever) -> None:
    case = EvaluationCase(
        id="t",
        question=QUESTION,
        expected_sources=["technical-api-limits"],
        required_terms=["exponential backoff", "not in any answer"],
        should_abstain=False,
    )
    pipeline = RagPipeline(retriever, ExtractiveGenerator(HashEmbedder()), min_score=0)
    output = pipeline.answer(QUESTION)
    assert "exponential backoff" in output.answer.text
    assert answer_relevance(case, output) == 0.5
    abstained = RagPipeline(
        retriever, ExtractiveGenerator(HashEmbedder()), min_score=0.99
    ).answer(QUESTION)
    assert answer_relevance(case, abstained) == 0.0  # not answering scores zero


def test_summary_on_calibration(retriever: Retriever) -> None:
    pipeline = RagPipeline(retriever, ExtractiveGenerator(HashEmbedder()), min_score=0)
    results = [evaluate_case(pipeline, c, 3) for c in load_cases(CALIBRATION)]
    summary = summarise(results)
    assert summary.cases == 6
    assert sum(summary.statuses.values()) == 6
    # min_score=0 answers everything: right for 3 supported, wrong for 3 others.
    assert summary.decision_accuracy == 0.5
    assert summary.faithfulness == 1.0
    assert summary.citation_validity == 1.0


# --- Command line --------------------------------------------------------------


def test_evaluate_command_writes_markdown_and_trace(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cli, "make_embedder", lambda model_key: HashEmbedder())
    args = [
        "evaluate",
        "--run", "minilm-paragraph",
        "--cases", str(CALIBRATION),
        "--config", str(FROZEN),
        "--output-dir", str(tmp_path),
        "--source", str(KNOWLEDGE_BASE),
    ]  # fmt: skip
    result = CliRunner().invoke(cli.main, args)
    assert result.exit_code == 0, result.output
    assert "Run minilm-paragraph (baseline) on 6 cases" in result.output
    markdown = (tmp_path / "minilm-paragraph__calibration.md").read_text("utf-8")
    assert "baseline (frozen for comparison)" in markdown
    assert all(f"| cal0{i} |" in markdown for i in range(1, 7))
    trace = json.loads((tmp_path / "minilm-paragraph__calibration.json").read_text())
    assert trace["settings"]["min_score"] == 0.46
    assert len(trace["results"]) == 6


def test_evaluate_rejects_an_unknown_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "make_embedder", lambda model_key: HashEmbedder())
    result = CliRunner().invoke(
        cli.main, ["evaluate", "--run", "nope", "--config", str(FROZEN)]
    )
    assert result.exit_code == 2
    assert "unknown run" in result.output
