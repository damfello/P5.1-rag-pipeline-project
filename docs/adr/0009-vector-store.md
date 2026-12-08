# 0009. Vector store

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Chunk vectors must be stored and searched by similarity, and every hit must
lead back to its chunk metadata (`document_id` for citations, `parent_id` for
small-to-big). The brief accepts a local Qdrant collection or a FAISS index;
another backend needs a justification. The brief also asks us to state
whether the backend is an **index** (a data structure for nearest-neighbour
search over vectors only) or a **database** (an index plus payload storage,
persistence, filtering and updates).

Size: 22 paragraph vectors and 45 sentence vectors per embedding model.

## Options considered
1. **Qdrant, local mode** (`qdrant-client`, already a dependency) – a vector
   database: each point stores its vector and its chunk as payload, so a hit
   returns citation metadata directly. Same client API as a Qdrant server.
   Cons: more abstraction; local mode targets small volumes.
2. **FAISS** (`faiss-cpu` 1.16.1, Windows wheels for Python 3.13 exist) – an
   in-process index: very fast, many index types for millions of vectors.
   Cons: stores vectors only; we would maintain the position-to-chunk table
   and persistence ourselves.
3. **NumPy brute force** – fully transparent matrix product. Cons: not the
   "real vector index" the brief asks for; would need a justification.

## Decision
Option 1: Qdrant local mode, in `northstar_rag.store`.

- One collection per strategy and embedding model, named
  `<strategy>__<model_key>` (e.g. `paragraph__minilm`), so the four
  experiment configurations never mix.
- Cosine distance (embedders return unit-length vectors).
- Payload: the full `Chunk` (`model_dump()`); hits are validated back through
  the `Chunk` contract (ADR 0004) when read.
- Building a collection deletes and recreates it, so it can never keep
  stale chunks from an earlier build.

## Rationale
Keeping the payload next to the vector removes a whole class of bugs
(position-to-chunk tables drifting out of sync) exactly where citations and
parent lookups depend on it. At this size speed is irrelevant for every
option; correctness and clarity decide.

## Consequences
- Qdrant local mode is exact (brute-force) search, suitable for this corpus;
  a larger corpus would move to a Qdrant server with an HNSW index, using
  the same client code.

## Comparison with the reference solution (after Milestone 1)
The reference also uses Qdrant local mode with cosine distance, `uuid5` point
IDs from chunk IDs, the chunk as payload, and validation before deleting a
collection. It uses a single collection (`northstar_support`) because it has
one configuration; we use one per strategy and model.
