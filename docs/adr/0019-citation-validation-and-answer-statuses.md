# 0019. Citation validation and answer statuses

- **Status:** Accepted
- **Date:** 2026-12-09

## Context
The brief requires citations such as `[billing-refunds]` and that citations
not present in the retrieved evidence are rejected. Every answer also needs
a clear outcome so evaluation can count decisions. Until now `ask` combined
retrieval, the abstention rule and the generator inline.

## Decision
A single pipeline, `northstar_rag.pipeline.RagPipeline.answer(question)`,
used by `ask` and by the evaluation:

1. Retrieve safe contexts (ADR 0012, ADR 0016).
2. Apply the abstention rule (ADR 0017): `blocked` or `abstained` return the
   fixed messages without calling the generator.
3. Generate (ADR 0018). A generator that finds nothing to say abstains.
4. **Validate citations, parsed from the answer text** (not from the
   generator's own list, so a future LLM cannot misreport them):
   - the answer contains at least one citation;
   - every cited ID belongs to a document among the retrieved safe contexts.
   If a rule fails, the answer is replaced by a fixed message and the status
   is `invalid_citations`; the rejected text is kept for the trace.

Statuses: `answered`, `abstained`, `blocked`, `invalid_citations`. For
decision accuracy only `answered` counts as answering.

## Rationale
The extractive generator cannot produce an invalid citation, but the check
belongs to the pipeline, not the generator: it must hold for any generator,
including a provider-backed one added later. Tests use fake generators that
cite a non-retrieved document or nothing at all.

## Consequences
- `ask` prints the status; the evaluation counts statuses per run.
- Rejected text is never shown as an answer.
