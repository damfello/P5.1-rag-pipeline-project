"""Turn chunks and questions into unit-length vectors.

See ADR 0007 (embedding models) and ADR 0008 (title in the embedding text).
"""

import hashlib
import re
from typing import Any, Protocol

import numpy as np
from pydantic import BaseModel, ConfigDict

from .ingestion import Chunk

# One row per text, float32, each row with length 1 (cosine = dot product).
Vectors = np.ndarray[Any, np.dtype[np.float32]]


class EmbeddingSpec(BaseModel):
    """A model and the exact text formats it expects for queries and documents."""

    model_config = ConfigDict(frozen=True)

    key: str
    name: str
    revision: str | None
    query_template: str
    document_template: str

    def format_query(self, question: str) -> str:
        return self.query_template.format(text=question.strip())

    def format_document(self, chunk: Chunk) -> str:
        return self.document_template.format(title=chunk.title, text=chunk.text)


MINILM = EmbeddingSpec(
    key="minilm",
    name="sentence-transformers/all-MiniLM-L6-v2",
    revision="1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
    query_template="{text}",
    document_template="{title}. {text}",
)
EMBEDDING_GEMMA = EmbeddingSpec(
    key="embeddinggemma",
    name="google/embeddinggemma-300m",
    revision="57c266a740f537b4dc058e1b0cda161fd15afa75",  # first download
    query_template="task: search result | query: {text}",
    document_template="title: {title} | text: {text}",
)
SPECS = {spec.key: spec for spec in (MINILM, EMBEDDING_GEMMA)}


def get_spec(key: str) -> EmbeddingSpec:
    """Look up a model by its short key, e.g. from configuration."""

    try:
        return SPECS[key]
    except KeyError:
        raise ValueError(
            f"Unknown embedding model {key!r}; choose one of {sorted(SPECS)}"
        ) from None


class Embedder(Protocol):
    """What the rest of the pipeline needs from any embedding model."""

    model_id: str
    dimension: int

    def embed_documents(self, chunks: list[Chunk]) -> Vectors: ...

    def embed_query(self, question: str) -> Vectors: ...


class SentenceTransformerEmbedder:
    """Real local model. `model` can be injected so tests need no download."""

    def __init__(self, spec: EmbeddingSpec, model: Any = None) -> None:
        if model is None:
            # Imported here so that tests and light commands skip torch.
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(spec.name, revision=spec.revision, device="cpu")
        self.spec = spec
        self.model_id = f"{spec.name}@{spec.revision or 'unpinned'}"
        self._model = model
        # Probe the real output size: the vector store must match it exactly.
        self.dimension = int(self._encode(["dimension probe"]).shape[1])

    def _encode(self, texts: list[str]) -> Vectors:
        vectors = self._model.encode(
            texts,
            prompt="",  # our templates already format the text (ADR 0008)
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)

    def embed_documents(self, chunks: list[Chunk]) -> Vectors:
        return self._encode([self.spec.format_document(chunk) for chunk in chunks])

    def embed_query(self, question: str) -> Vectors:
        return self._encode([self.spec.format_query(question)])[0]


class HashEmbedder:
    """Deterministic word-hashing vectors for tests. Not a semantic model."""

    def __init__(self, spec: EmbeddingSpec = MINILM, dimension: int = 512) -> None:
        self.spec = spec
        self.model_id = "hash-test-only"
        self.dimension = dimension

    def _encode(self, texts: list[str]) -> Vectors:
        matrix = np.zeros((len(texts), self.dimension), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                digest = hashlib.sha256(word.encode("utf-8")).digest()
                matrix[row, int.from_bytes(digest[:4], "big") % self.dimension] += 1
            norm = np.linalg.norm(matrix[row])
            if norm:
                matrix[row] /= norm
        return matrix

    def embed_documents(self, chunks: list[Chunk]) -> Vectors:
        return self._encode([self.spec.format_document(chunk) for chunk in chunks])

    def embed_query(self, question: str) -> Vectors:
        return self._encode([self.spec.format_query(question)])[0]
