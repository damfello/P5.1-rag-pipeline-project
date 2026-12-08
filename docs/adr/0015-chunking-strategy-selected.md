# 0015. Chunking strategy selected: paragraphs

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Step 2 of the experiment protocol (ADR 0005, ADR 0007): with the selected
model (EmbeddingGemma, ADR 0014), compare `paragraph` and `small_to_big` on
`calibration.json` with the metrics of ADR 0013.

## Results (EmbeddingGemma)

| k | Metric | paragraph | small_to_big |
|---|---|---|---|
| 1 | recall / precision / MRR / term coverage | 1.00 / 1.00 / 1.00 / 0.67 | 1.00 / 1.00 / 1.00 / 0.67 |
| 3 | recall / precision / MRR / term coverage | 1.00 / 0.67 / 1.00 / 1.00 | 1.00 / 0.67 / 1.00 / 1.00 |
| 5 | recall / precision / MRR / term coverage | 1.00 / 0.47 / 1.00 / 1.00 | 1.00 / 0.47 / 1.00 / 1.00 |
| | Margin supported vs should abstain | 0.197 | 0.209 |

The top-3 contexts are the same set for cal01 and cal03 (different order)
and differ only in the off-topic third context for cal02.

Why they tie: small-to-big helps when a chunk is long and its vector
averages many topics. Here paragraphs have about 2 sentences, so a
paragraph vector is already almost as specific as a sentence vector.

Safety observation: with `small_to_big`, cal03 (an API rate-limit question)
retrieves `retrieved-content-safety-1`, the paragraph holding the
prompt-injection example that mentions an API key, at rank 5. It is outside
k = 3, but it shows that injected content can reach the candidate list.

## Options considered
1. **paragraph** – same metrics; simpler (22 vectors instead of 45, no
   orphan sentences).
2. **small_to_big** – same metrics (margin +0.012, negligible); more moving
   parts; better suited to long documents this corpus does not have.
3. **Keep both** – doubles every later step (two thresholds to calibrate,
   two runs) although calibration cannot separate them.

## Decision
`paragraph`. With ties, the simpler option wins (parsimony).

## Consequences
- The rest of Milestone 2 is built and calibrated with EmbeddingGemma +
  paragraphs.
- Both strategies (and MiniLM as baseline) are still evaluated on
  `questions.json` after freezing, as ADR 0005 requires.
- Revisit `small_to_big` if documents with long paragraphs are added.
- The safety filter must handle injected text that reaches retrieval.
