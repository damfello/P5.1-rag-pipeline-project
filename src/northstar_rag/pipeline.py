"""One question in, one checked answer out (ADR 0019)."""

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from .abstention import MIN_SCORE, Decision, decide
from .generation import (
    ABSTAIN_ANSWER,
    GeneratedAnswer,
    Generator,
    abstain_answer,
    blocked_answer,
)
from .retrieval import DEFAULT_K, RetrievalResult, RetrievedContext, Retriever

CITATION = re.compile(r"\[([^\[\]\n]{1,80})\]")
INVALID_CITATIONS_ANSWER = (
    "I could not produce an answer with valid citations from the approved "
    "knowledge base."
)


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"
    BLOCKED = "blocked"
    INVALID_CITATIONS = "invalid_citations"


class PipelineAnswer(BaseModel):
    """Everything needed to show, evaluate and trace one answer."""

    model_config = ConfigDict(frozen=True)

    question: str
    status: AnswerStatus
    answer: GeneratedAnswer  # what the user sees
    decision: Decision
    retrieval: RetrievalResult
    citation_problems: list[str]  # why citations were rejected, if they were
    rejected_text: str | None  # the generator's text when it was rejected


def citation_problems(text: str, contexts: list[RetrievedContext]) -> list[str]:
    """Rules checked on the answer text itself, not on the generator's report."""

    cited = CITATION.findall(text)
    if not cited:
        return ["the answer has no citation"]
    allowed = {context.parent.document_id for context in contexts}
    return [
        f"[{document_id}] is not among the retrieved documents"
        for document_id in dict.fromkeys(cited)
        if document_id not in allowed
    ]


class RagPipeline:
    """Retrieve → decide → generate → validate citations."""

    def __init__(
        self,
        retriever: Retriever,
        generator: Generator,
        k: int = DEFAULT_K,
        min_score: float = MIN_SCORE,
    ) -> None:
        self._retriever = retriever
        self._generator = generator
        self._k = k
        self._min_score = min_score

    def answer(self, question: str) -> PipelineAnswer:
        retrieval = self._retriever.retrieve(question, self._k)
        decision = decide(retrieval, self._min_score)

        def result(
            status: AnswerStatus,
            answer: GeneratedAnswer,
            problems: list[str] | None = None,
            rejected: str | None = None,
        ) -> PipelineAnswer:
            return PipelineAnswer(
                question=question,
                status=status,
                answer=answer,
                decision=decision,
                retrieval=retrieval,
                citation_problems=problems or [],
                rejected_text=rejected,
            )

        if decision is Decision.BLOCKED:
            return result(AnswerStatus.BLOCKED, blocked_answer())
        if decision is Decision.ABSTAIN:
            return result(AnswerStatus.ABSTAINED, abstain_answer())

        generated = self._generator.generate(question, retrieval.contexts)
        if generated.text == ABSTAIN_ANSWER:
            return result(AnswerStatus.ABSTAINED, generated)
        problems = citation_problems(generated.text, retrieval.contexts)
        if problems:
            rejected = GeneratedAnswer(
                text=INVALID_CITATIONS_ANSWER,
                citations=[],
                evidence=[],
                best_sentence_score=generated.best_sentence_score,
            )
            return result(
                AnswerStatus.INVALID_CITATIONS, rejected, problems, generated.text
            )
        return result(AnswerStatus.ANSWERED, generated)
