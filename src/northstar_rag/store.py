"""In-memory Qdrant vector store (ADR 0009, ADR 0010)."""

from uuid import NAMESPACE_URL, uuid5

import numpy as np
from pydantic import BaseModel, ConfigDict
from qdrant_client import QdrantClient, models

from .embeddings import Vectors
from .ingestion import Chunk


class SearchHit(BaseModel):
    """A retrieved chunk and its cosine similarity to the question."""

    model_config = ConfigDict(frozen=True)

    chunk: Chunk
    score: float


def collection_name(strategy: str, model_key: str) -> str:
    """One collection per experiment configuration, e.g. `paragraph__minilm`."""

    return f"{strategy}__{model_key}"


class VectorStore:
    """Qdrant in local in-memory mode: built from scratch by every command."""

    def __init__(self) -> None:
        self._client = QdrantClient(":memory:")

    def build(self, collection: str, chunks: list[Chunk], vectors: Vectors) -> None:
        """(Re)create a collection holding exactly these chunks and vectors."""

        # Validate everything before touching an existing collection.
        if not chunks:
            raise ValueError("Cannot index an empty list of chunks.")
        if vectors.ndim != 2 or vectors.shape[0] != len(chunks):
            raise ValueError("Provide exactly one vector per chunk.")
        if not np.isfinite(vectors).all():
            raise ValueError("Vectors must contain only finite numbers.")
        if len({chunk.chunk_id for chunk in chunks}) != len(chunks):
            raise ValueError("Chunk IDs must be unique within a collection.")

        if self._client.collection_exists(collection):
            self._client.delete_collection(collection)  # never keep stale chunks
        self._client.create_collection(
            collection_name=collection,
            vectors_config=models.VectorParams(
                size=vectors.shape[1], distance=models.Distance.COSINE
            ),
        )
        self._client.upsert(
            collection_name=collection,
            points=[
                models.PointStruct(
                    id=str(uuid5(NAMESPACE_URL, chunk.chunk_id)),  # stable ID
                    vector=vector.tolist(),
                    payload=chunk.model_dump(),  # metadata travels with the vector
                )
                for chunk, vector in zip(chunks, vectors, strict=True)
            ],
        )

    def count(self, collection: str) -> int:
        return self._client.count(collection_name=collection, exact=True).count

    def search(
        self, collection: str, query_vector: Vectors, limit: int
    ) -> list[SearchHit]:
        """Return the `limit` most similar chunks, best first."""

        if limit < 1:
            raise ValueError("limit must be at least 1.")
        response = self._client.query_points(
            collection_name=collection,
            query=query_vector.tolist(),
            limit=limit,
            with_payload=True,
        )
        return [
            # The payload passes through the Chunk contract again on the way out.
            SearchHit(chunk=Chunk.model_validate(point.payload), score=point.score)
            for point in response.points
        ]

    def close(self) -> None:
        self._client.close()
