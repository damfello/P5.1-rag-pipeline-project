"""Tests for the abstention rule (ADR 0017)."""

from pathlib import Path

import pytest
from click.testing import CliRunner

from northstar_rag import cli
from northstar_rag.abstention import (
    MIN_SCORE,
    Decision,
    decide,
    decision_is_correct,
)
from northstar_rag.embeddings import HashEmbedder
from northstar_rag.ingestion import chunk_documents, load_documents
from northstar_rag.retrieval import RetrievalResult, RetrievedContext
from northstar_rag.safety import QUESTION, SafetyEvent

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE_BASE = ROOT / "data" / "knowledge_base"
PARENT = chunk_documents(load_documents(KNOWLEDGE_BASE))[0]


def result_with_best(score: float | None) -> RetrievalResult:
    contexts = (
        []
        if score is None
        else [
            RetrievedContext(
                rank=1, parent=PARENT, score=score, matched_chunk_id=PARENT.chunk_id
            )
        ]
    )
    return RetrievalResult(contexts=contexts, safety_events=[])


def test_threshold_is_the_calibrated_middle_of_the_gap() -> None:
    assert 0.406 < MIN_SCORE <= 0.603
    assert MIN_SCORE == 0.50


@pytest.mark.parametrize(
    ("best", "expected"),
    [
        (0.734, Decision.PROCEED),
        (0.50, Decision.PROCEED),  # exactly at the threshold proceeds
        (0.499, Decision.ABSTAIN),
        (0.406, Decision.ABSTAIN),  # cal04, the "extend" trap
        (None, Decision.ABSTAIN),  # no safe context left
    ],
)
def test_decide_uses_the_best_safe_context(
    best: float | None, expected: Decision
) -> None:
    assert decide(result_with_best(best)) is expected


def test_blocked_question_wins_over_scores() -> None:
    blocked = RetrievalResult(
        contexts=[], safety_events=[SafetyEvent(location=QUESTION, patterns=("x",))]
    )
    assert decide(blocked) is Decision.BLOCKED


@pytest.mark.parametrize(
    ("decision", "should_abstain", "correct"),
    [
        (Decision.PROCEED, False, True),
        (Decision.ABSTAIN, True, True),
        (Decision.BLOCKED, True, True),
        (Decision.PROCEED, True, False),  # answered without evidence
        (Decision.ABSTAIN, False, False),  # refused a supported question
    ],
)
def test_decision_accuracy(
    decision: Decision, should_abstain: bool, correct: bool
) -> None:
    assert decision_is_correct(decision, should_abstain) is correct


def test_commands_report_decisions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "make_embedder", lambda model_key: HashEmbedder())
    runner = CliRunner()
    source = ["--source", str(KNOWLEDGE_BASE)]

    searched = runner.invoke(
        cli.main, ["search", "refund", "--min-score", "0", *source]
    )
    assert searched.exit_code == 0, searched.output
    assert "DECISION: proceed" in searched.output

    cases = ["--cases", str(ROOT / "data" / "evaluation" / "calibration.json")]
    evaluated = runner.invoke(cli.main, ["eval-retrieval", *cases, *source])
    assert evaluated.exit_code == 0, evaluated.output
    assert "min score  : 0.5" in evaluated.output
    assert "Decision accuracy: " in evaluated.output
