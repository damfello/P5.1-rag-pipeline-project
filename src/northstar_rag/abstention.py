"""Decide whether the retrieved evidence is enough to answer (ADR 0017)."""

from enum import StrEnum

from .retrieval import RetrievalResult

# Calibrated on calibration.json for EmbeddingGemma + paragraphs only:
# middle of the gap between 0.406 (unsupported) and 0.603 (supported).
MIN_SCORE = 0.50


class Decision(StrEnum):
    PROCEED = "proceed"  # pass the safe contexts to the generator
    ABSTAIN = "abstain"  # not enough evidence
    BLOCKED = "blocked"  # injection attempt in the question


def decide(result: RetrievalResult, min_score: float = MIN_SCORE) -> Decision:
    """Blocked beats everything; then abstain unless the best context reaches τ."""

    if result.blocked:
        return Decision.BLOCKED
    if not result.contexts or result.contexts[0].score < min_score:
        return Decision.ABSTAIN
    return Decision.PROCEED


def decision_is_correct(decision: Decision, should_abstain: bool) -> bool:
    """Business metric: proceed on supported questions, refuse on the others."""

    return (decision is Decision.PROCEED) != should_abstain
