"""Turn a question into k ranked, safe contexts (ADR 0012, ADR 0016)."""

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from .embeddings import Embedder, Vectors
from .indexing import BuiltIndex
from .ingestion import Chunk
from .safety import QUESTION, SafetyEvent, detect_injection
from .store import SearchHit

DEFAULT_K = 3
CANDIDATE_FACTOR = 5  # request k × 5 raw hits before dropping repeated parents


class Searchable(Protocol):
    """The part of VectorStore that retrieval needs (lets tests use a stub)."""

    def search(
        self, collection: str, query_vector: Vectors, limit: int
    ) -> list[SearchHit]: ...


class RetrievedContext(BaseModel):
    """One context unit for the generator, with how it was found."""

    model_config = ConfigDict(frozen=True)

    rank: int  # 1 = best
    parent: Chunk  # the paragraph passed to generation
    score: float  # best score among its search units (max rule)
    matched_chunk_id: str  # the search unit that produced the score


class RetrievalResult(BaseModel):
    """The safe contexts for a question, and what the safety filter removed."""

    model_config = ConfigDict(frozen=True)

    contexts: list[RetrievedContext]
    safety_events: list[SafetyEvent]

    @property
    def blocked(self) -> bool:
        """True when the question itself contained an injection attempt."""

        return any(event.location == QUESTION for event in self.safety_events)


class Retriever:
    """Search, map hits to parents, drop repeats, keep the first k."""

    def __init__(self, store: Searchable, embedder: Embedder, index: BuiltIndex):
        self._store = store
        self._embedder = embedder
        self._collection = index.summary.collection
        self._parents = index.parents

    def retrieve(self, question: str, k: int = DEFAULT_K) -> RetrievalResult:
        if k < 1:
            raise ValueError("k must be at least 1.")
        if not question.strip():
            raise ValueError("The question is empty.")
        if patterns := detect_injection(question):  # direct injection: no search
            return RetrievalResult(
                contexts=[],
                safety_events=[SafetyEvent(location=QUESTION, patterns=patterns)],
            )
        candidates = self._store.search(
            self._collection,
            self._embedder.embed_query(question),
            limit=k * CANDIDATE_FACTOR,
        )
        contexts: list[RetrievedContext] = []
        events: list[SafetyEvent] = []
        seen: set[str] = set()
        for hit in candidates:  # best first, so the first hit of a parent is its max
            parent_id = hit.chunk.parent_id
            if parent_id in seen:
                continue  # a repeated parent: its best sentence was already used
            seen.add(parent_id)
            parent = self._parents[parent_id]
            # Scan what the generator would read: the parent, not only the hit.
            if patterns := detect_injection(f"{parent.title}\n{parent.text}"):
                events.append(SafetyEvent(location=parent_id, patterns=patterns))
                continue  # dropped before it counts towards k
            contexts.append(
                RetrievedContext(
                    rank=len(contexts) + 1,
                    parent=parent,
                    score=hit.score,
                    matched_chunk_id=hit.chunk.chunk_id,
                )
            )
            if len(contexts) == k:
                break
        return RetrievalResult(contexts=contexts, safety_events=events)
