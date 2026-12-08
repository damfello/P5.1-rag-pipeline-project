# 0007. Embedding models

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Every chunk and every question must become a vector. The brief asks for a
local-first system that runs without API keys, and for the embedding model
name and version to be recorded. The same model must work for paragraph
chunks and for sentence chunks (ADR 0005).

## Options considered
1. **`sentence-transformers/all-MiniLM-L6-v2`** – local, 22M parameters,
   384 dimensions, no licence gate; the model used by the reference
   solution. Cons: older and weaker than current models.
2. **`google/embeddinggemma-300m`** – Google's open embedding model, local,
   300M parameters, 768 dimensions (Matryoshka: 512/256/128 possible),
   2048-token input, separate query and document prompts. Cons: heavier
   download; Hugging Face login and licence acceptance required.
3. **Gemini API (`gemini-embedding-001`)** – strongest, 3072 dimensions.
   Cons: every command (indexing, evaluation, even the no-key dry path)
   would need an API key and network access, which breaks the local-first
   requirement; the provider controls model versions.

## Decision
Options 1 and 2, compared as an experiment; option 3 is deferred.

- One swappable embedder (`northstar_rag.embeddings`); the model is chosen by
  name (`minilm` or `embeddinggemma`).
- MiniLM is the baseline, EmbeddingGemma the candidate.
- Protocol, one variable at a time:
  1. Compare the two models with the `paragraph` strategy fixed; choose on
     `calibration.json`.
  2. With the chosen model, compare `paragraph` vs `small_to_big` (ADR 0005).
- Versions: MiniLM is pinned to revision
  `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` (the revision pinned by the
  course). EmbeddingGemma is pinned to revision
  `57c266a740f537b4dc058e1b0cda161fd15afa75`, the revision of the first
  download on 2026-12-08 (read from the local Hugging Face cache); verified
  on Duvan's machine to load and return 768-dimensional vectors.
- Gemini API embeddings may be added later as an optional comparison; they
  must never be required to run the project.

## Rationale
Starting from a simple baseline shows whether the larger model earns its
cost. Both candidates run locally, so the no-key requirement holds. Changing
one variable per step keeps every metric difference explainable.

## Consequences
- Claude's workspace cannot download from Hugging Face (HTTP 403), so runs
  with the real models happen on Duvan's machine; results are pasted back
  before any claim about them is made.
- Tests never download a model: they use a deterministic `HashEmbedder` and
  an injected fake model.
- Using EmbeddingGemma requires a Hugging Face account, accepting Google's
  licence on the model page, and `hf auth login` once per machine.

## Comparison with the reference solution (after Milestone 1)
The reference uses MiniLM only, pinned to the same revision (our pin was
taken from the course configuration). It has no second model and no
query/document templates.

Measured on Duvan's machine (one run each, Windows, CPU): loading takes
13.0-13.3 s for MiniLM and 16.1-16.3 s for EmbeddingGemma; embedding and
indexing takes 0.3 s for MiniLM and 2.4 s (22 paragraphs) / 3.1 s
(45 sentences) for EmbeddingGemma.
