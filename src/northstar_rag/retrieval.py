"""Turn a question into k ranked contexts for the generator (ADR 0012)."""

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from .embeddings import Embedder, Vectors
from .indexing import BuiltIndex
from .ingestion import Chunk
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


class Retriever:
    """Search, map hits to parents, drop repeats, keep the first k."""

    def __init__(self, store: Searchable, embedder: Embedder, index: BuiltIndex):
        self._store = store
        self._embedder = embedder
        self._collection = index.summary.collection
        self._parents = index.parents

    def retrieve(self, question: str, k: int = DEFAULT_K) -> list[RetrievedContext]:
        if k < 1:
            raise ValueError("k must be at least 1.")
        if not question.strip():
            raise ValueError("The question is empty.")
        candidates = self._store.search(
            self._collection,
            self._embedder.embed_query(question),
            limit=k * CANDIDATE_FACTOR,
        )
        contexts: list[RetrievedContext] = []
        seen: set[str] = set()
        for hit in candidates:  # best first, so the first hit of a parent is its max
            parent_id = hit.chunk.parent_id
            if parent_id in seen:
                continue  # a repeated parent: its best sentence was already used
            seen.add(parent_id)
            contexts.append(
                RetrievedContext(
                    rank=len(contexts) + 1,
                    parent=self._parents[parent_id],
                    score=hit.score,
                    matched_chunk_id=hit.chunk.chunk_id,
                )
            )
            if len(contexts) == k:
                break
        return contexts
