"""Retrieval-only metrics at several cut-offs (ADR 0013)."""

import re
from statistics import fmean

from pydantic import BaseModel, ConfigDict

from .abstention import MIN_SCORE, Decision, decide, decision_is_correct
from .cases import EvaluationCase
from .retrieval import RetrievedContext, Retriever
from .safety import SafetyEvent

CUTOFFS = (1, 3, 5)


class CutoffScores(BaseModel):
    """Metrics for one supported case at one cut-off k."""

    model_config = ConfigDict(frozen=True)

    recall: float
    precision: float
    reciprocal_rank: float
    term_coverage: float


class CaseRetrieval(BaseModel):
    """What was retrieved for one case, and how good it was."""

    model_config = ConfigDict(frozen=True)

    case: EvaluationCase
    contexts: list[RetrievedContext]
    top_score: float | None  # None only if nothing was retrieved
    scores: dict[int, CutoffScores]  # empty for should_abstain cases
    safety_events: list[SafetyEvent]  # unsafe parents dropped (ADR 0016)
    decision: Decision  # retrieval-stage decision (ADR 0017)
    decision_correct: bool


def normalise(text: str) -> str:
    return " ".join(re.findall(r"\S+", text.lower()))


def score_cutoff(
    case: EvaluationCase, contexts: list[RetrievedContext], k: int
) -> CutoffScores:
    top = contexts[:k]
    expected = set(case.expected_sources)
    relevant = [c.parent.document_id in expected for c in top]
    found = {c.parent.document_id for c in top} & expected
    first = next((rank for rank, hit in enumerate(relevant, start=1) if hit), None)
    text = normalise(" ".join(c.parent.text for c in top))
    terms_found = [term for term in case.required_terms if normalise(term) in text]
    return CutoffScores(
        recall=len(found) / len(expected),
        precision=sum(relevant) / k,
        reciprocal_rank=1 / first if first else 0.0,
        term_coverage=len(terms_found) / len(case.required_terms),
    )


def evaluate_case(
    retriever: Retriever,
    case: EvaluationCase,
    cutoffs: tuple[int, ...] = CUTOFFS,
    min_score: float = MIN_SCORE,
) -> CaseRetrieval:
    result = retriever.retrieve(case.question, k=max(cutoffs))
    decision = decide(result, min_score)
    contexts = result.contexts
    scores = (
        {}
        if case.should_abstain
        else {k: score_cutoff(case, contexts, k) for k in cutoffs}
    )
    return CaseRetrieval(
        case=case,
        contexts=contexts,
        top_score=contexts[0].score if contexts else None,
        scores=scores,
        safety_events=result.safety_events,
        decision=decision,
        decision_correct=decision_is_correct(decision, case.should_abstain),
    )


def averages(results: list[CaseRetrieval]) -> dict[int, CutoffScores]:
    """Mean of each metric over supported cases, per cut-off."""

    supported = [r for r in results if r.scores]
    if not supported:
        return {}
    return {
        k: CutoffScores(
            recall=fmean(r.scores[k].recall for r in supported),
            precision=fmean(r.scores[k].precision for r in supported),
            reciprocal_rank=fmean(r.scores[k].reciprocal_rank for r in supported),
            term_coverage=fmean(r.scores[k].term_coverage for r in supported),
        )
        for k in supported[0].scores
    }
