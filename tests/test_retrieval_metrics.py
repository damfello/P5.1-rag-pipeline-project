"""Tests for evaluation cases and retrieval metrics (ADR 0013)."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from pydantic import ValidationError

from northstar_rag import cli
from northstar_rag.cases import EvaluationCase, load_cases
from northstar_rag.embeddings import HashEmbedder
from northstar_rag.indexing import Strategy, build_index
from northstar_rag.ingestion import chunk_documents, load_documents
from northstar_rag.retrieval import RetrievedContext, Retriever
from northstar_rag.retrieval_metrics import averages, evaluate_case, score_cutoff
from northstar_rag.store import VectorStore

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE_BASE = ROOT / "data" / "knowledge_base"
CALIBRATION = ROOT / "data" / "evaluation" / "calibration.json"
PARENTS = {c.chunk_id: c for c in chunk_documents(load_documents(KNOWLEDGE_BASE))}


def contexts(*chunk_ids: str) -> list[RetrievedContext]:
    return [
        RetrievedContext(
            rank=rank,
            parent=PARENTS[chunk_id],
            score=1 - rank / 10,
            matched_chunk_id=chunk_id,
        )
        for rank, chunk_id in enumerate(chunk_ids, start=1)
    ]


def case(sources: list[str], terms: list[str]) -> EvaluationCase:
    return EvaluationCase(
        id="t1",
        question="q",
        expected_sources=sources,
        required_terms=terms,
        should_abstain=False,
    )


# --- Case contract --------------------------------------------------------


def test_calibration_cases_load() -> None:
    cases = load_cases(CALIBRATION)
    assert len(cases) == 6
    assert sum(not c.should_abstain for c in cases) == 3


@pytest.mark.parametrize(
    ("sources", "terms", "abstain"),
    [
        ([], [], False),
        (["billing-refunds"], [], False),
        (["billing-refunds"], [], True),
    ],
)
def test_inconsistent_labels_are_rejected(
    sources: list[str], terms: list[str], abstain: bool
) -> None:
    with pytest.raises(ValidationError):
        EvaluationCase(
            id="x",
            question="q",
            expected_sources=sources,
            required_terms=terms,
            should_abstain=abstain,
        )


def test_duplicate_case_ids_are_rejected(tmp_path: Path) -> None:
    item = {
        "id": "dup",
        "question": "q",
        "expected_sources": [],
        "required_terms": [],
        "should_abstain": True,
    }
    path = tmp_path / "cases.json"
    path.write_text(json.dumps([item, item]), encoding="utf-8")
    with pytest.raises(ValueError, match="unique"):
        load_cases(path)


# --- Metric definitions (the cal01 example from ADR 0013) ------------------


def test_right_document_wrong_paragraph_is_visible_in_term_coverage() -> None:
    cal01 = case(["billing-refunds"], ["invoice number", "payment references"])
    retrieved = contexts(
        "invoice-corrections-1", "billing-refunds-2", "billing-refunds-0"
    )
    at1, at3 = (score_cutoff(cal01, retrieved, k) for k in (1, 3))
    assert (at1.recall, at1.reciprocal_rank, at1.term_coverage) == (0.0, 0.0, 0.0)
    assert at3.recall == 1.0
    assert at3.reciprocal_rank == 0.5  # expected document first seen at rank 2
    assert at3.precision == pytest.approx(2 / 3)
    assert at3.term_coverage == 1.0  # the facts only arrive with rank 3


def test_multi_source_recall_counts_each_expected_document() -> None:
    q09 = case(["privacy-data", "technical-incidents"], ["never"])
    retrieved = contexts("privacy-data-0", "account-mfa-0", "technical-incidents-1")
    assert score_cutoff(q09, retrieved, 1).recall == 0.5
    assert score_cutoff(q09, retrieved, 3).recall == 1.0


def test_term_matching_ignores_case_and_spacing() -> None:
    terms_case = case(["account-password"], ["20   MINUTES"])
    assert (
        score_cutoff(terms_case, contexts("account-password-0"), 1).term_coverage == 1
    )


# --- End to end with HashEmbedder ------------------------------------------


def test_evaluate_calibration_end_to_end() -> None:
    store = VectorStore()
    try:
        embedder = HashEmbedder()
        built = build_index(store, embedder, Strategy.PARAGRAPH, KNOWLEDGE_BASE, "h")
        retriever = Retriever(store, embedder, built)
        results = [evaluate_case(retriever, c) for c in load_cases(CALIBRATION)]
    finally:
        store.close()
    assert len(results) == 6
    assert all(len(r.contexts) == 5 for r in results)
    abstain = [r for r in results if r.case.should_abstain]
    assert all(r.scores == {} and r.top_score is not None for r in abstain)
    means = averages(results)
    assert list(means) == [1, 3, 5]
    assert means[1].recall <= means[3].recall <= means[5].recall  # never decreases


def test_eval_retrieval_command(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "make_embedder", lambda model_key: HashEmbedder())
    args = ["eval-retrieval", "--cases", str(CALIBRATION)]
    result = CliRunner().invoke(cli.main, [*args, "--source", str(KNOWLEDGE_BASE)])
    assert result.exit_code == 0, result.output
    assert "6 cases (3 supported, 3 should abstain)" in result.output
    assert "cal05  top score:" in result.output
    assert "Averages over 3 supported cases" in result.output
