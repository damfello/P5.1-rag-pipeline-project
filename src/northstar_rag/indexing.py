"""Build the searchable index for one experiment configuration.

Load → chunk → embed → store, for a strategy (ADR 0005) and a model (ADR 0007).
"""

from collections import Counter
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from .embeddings import Embedder
from .ingestion import Chunk, chunk_documents, load_documents, sentence_chunks
from .store import VectorStore, collection_name


class Strategy(StrEnum):
    """What is indexed as the search unit."""

    PARAGRAPH = "paragraph"
    SMALL_TO_BIG = "small_to_big"


class IndexSummary(BaseModel):
    """What was built, so every run can print and record its configuration."""

    model_config = ConfigDict(frozen=True)

    collection: str
    strategy: Strategy
    model_id: str
    dimension: int
    documents: int
    indexed_chunks: int
    stored_points: int
    chunks_per_document: dict[str, int]
    sample: Chunk


class BuiltIndex(BaseModel):
    """A built collection plus the parent chunks its hits point to."""

    model_config = ConfigDict(frozen=True)

    summary: IndexSummary
    parents: dict[str, Chunk]  # parent_id -> paragraph chunk (context unit)


def search_units(parents: list[Chunk], strategy: Strategy) -> list[Chunk]:
    """Paragraphs search as themselves; small-to-big searches their sentences."""

    if strategy is Strategy.PARAGRAPH:
        return parents
    return sentence_chunks(parents)


def build_index(
    store: VectorStore,
    embedder: Embedder,
    strategy: Strategy,
    source_dir: Path,
    model_key: str,
) -> BuiltIndex:
    """Rebuild one collection from the source documents (ADR 0010)."""

    documents = load_documents(source_dir)
    parents = chunk_documents(documents)
    units = search_units(parents, strategy)
    collection = collection_name(strategy.value, model_key)
    store.build(collection, units, embedder.embed_documents(units))
    summary = IndexSummary(
        collection=collection,
        strategy=strategy,
        model_id=embedder.model_id,
        dimension=embedder.dimension,
        documents=len(documents),
        indexed_chunks=len(units),
        stored_points=store.count(collection),  # read back from Qdrant
        chunks_per_document=dict(Counter(unit.document_id for unit in units)),
        sample=units[0],
    )
    return BuiltIndex(
        summary=summary, parents={parent.chunk_id: parent for parent in parents}
    )
