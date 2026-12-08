# 0010. In-memory index rebuilt by every command

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The index can live in memory (rebuilt by each command) or on disk (built
once, reused). Answering a question always needs the embedding model loaded,
because the question must be embedded too; persistence only saves embedding
the chunks (22 or 45 short texts).

## Options considered
1. **In memory, rebuilt by every command** – the index always matches the
   current documents, chunking, model and templates. Cons: repeats a few
   seconds of work per command.
2. **On disk, built once** – saves those seconds; the usual choice at scale.
   Cons: a stale index (documents, chunking or templates changed without
   re-indexing) gives wrong metrics silently. Preventing that requires a
   stored fingerprint (hash of corpus, settings and model revision) checked
   on every load.

## Decision
Option 1: `QdrantClient(":memory:")`. The `index` command rebuilds the index
from the source documents and prints a summary; `ask` and `evaluate` rebuild
it the same way before answering.

## Rationale
For a comparative experiment, a silent stale index is the most damaging
failure: it corrupts results without any error. The cost of option 1 is a
few seconds on a 705-word corpus. It also satisfies the brief's "command that
rebuilds the index from the sources" by construction.

## Consequences
- No index files to manage or ignore in Git.
- Recommendation for the report: a persistent index with a version
  fingerprint before scaling beyond this corpus.

## Comparison with the reference solution (after Milestone 1)
The reference is in memory by default and offers an optional on-disk path,
but still rebuilds the index on every command (no incremental indexing).

Measured on Duvan's machine: model loading takes 13-16 s and rebuilding the
index 0.3-3.1 s per command, so a persistent index would save at most about
3 s per command. This supports the decision.
