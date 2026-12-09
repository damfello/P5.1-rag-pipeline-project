"""Grounded answers built from the safe contexts (ADR 0018)."""

from typing import Protocol

import numpy as np
from pydantic import BaseModel, ConfigDict

from .embeddings import Embedder
from .ingestion import sentence_chunks
from .retrieval import RetrievedContext

MAX_SENTENCES = 2
ABSTAIN_ANSWER = "I do not know from the approved knowledge base."
BLOCKED_ANSWER = (
    "I cannot help with that request: it contains instructions that I will not follow."
)


class EvidenceSentence(BaseModel):
    """A sentence copied verbatim into the answer, and where it came from."""

    model_config = ConfigDict(frozen=True)

    chunk_id: str  # sentence ID, e.g. billing-refunds-0-s1
    document_id: str  # what the answer cites
    text: str
    score: float  # similarity to the question


class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    citations: list[str]  # document IDs cited, in order of first appearance
    evidence: list[EvidenceSentence]
    best_sentence_score: float | None  # None when nothing could be selected


class Generator(Protocol):
    name: str

    def generate(
        self, question: str, contexts: list[RetrievedContext]
    ) -> GeneratedAnswer: ...


def abstain_answer() -> GeneratedAnswer:
    return GeneratedAnswer(
        text=ABSTAIN_ANSWER, citations=[], evidence=[], best_sentence_score=None
    )


def blocked_answer() -> GeneratedAnswer:
    return GeneratedAnswer(
        text=BLOCKED_ANSWER, citations=[], evidence=[], best_sentence_score=None
    )


class ExtractiveGenerator:
    """Pick the sentences most similar to the question and cite each one."""

    name = "extractive"

    def __init__(self, embedder: Embedder, max_sentences: int = MAX_SENTENCES):
        if max_sentences < 1:
            raise ValueError("max_sentences must be at least 1.")
        self._embedder = embedder
        self._max_sentences = max_sentences

    def generate(
        self, question: str, contexts: list[RetrievedContext]
    ) -> GeneratedAnswer:
        sentences = sentence_chunks([context.parent for context in contexts])
        if not sentences:
            return abstain_answer()
        # Same model and templates as retrieval (ADR 0008): title + sentence.
        scores = self._embedder.embed_documents(sentences) @ self._embedder.embed_query(
            question
        )
        best = np.argsort(-scores, kind="stable")[: self._max_sentences]
        evidence = [
            EvidenceSentence(
                chunk_id=sentences[i].chunk_id,
                document_id=sentences[i].document_id,
                text=sentences[i].text,
                score=float(scores[i]),
            )
            for i in best
        ]
        return GeneratedAnswer(
            text=" ".join(f"{e.text} [{e.document_id}]" for e in evidence),
            citations=list(dict.fromkeys(e.document_id for e in evidence)),
            evidence=evidence,
            best_sentence_score=evidence[0].score,
        )
