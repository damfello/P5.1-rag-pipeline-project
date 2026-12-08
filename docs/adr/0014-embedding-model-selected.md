# 0014. Embedding model selected: EmbeddingGemma

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Step 1 of the experiment protocol (ADR 0007): compare the two embedding
models with the `paragraph` strategy fixed, on `calibration.json` (3
supported and 3 should-abstain cases), with the metrics of ADR 0013. Runs
made on Duvan's machine with the pinned revisions.

## Results (paragraph strategy)

| k | Metric | MiniLM | EmbeddingGemma |
|---|---|---|---|
| 1 | recall / precision / MRR / term coverage | 0.67 / 0.67 / 0.67 / 0.33 | 1.00 / 1.00 / 1.00 / 0.67 |
| 3 | recall / precision / MRR / term coverage | 1.00 / 0.67 / 0.83 / 1.00 | 1.00 / 0.67 / 1.00 / 1.00 |
| 5 | recall / precision / MRR / term coverage | 1.00 / 0.47 / 0.83 / 1.00 | 1.00 / 0.47 / 1.00 / 1.00 |

Top scores (highest-scoring context per question):

| | Lowest top score, supported | Highest top score, should abstain | Margin |
|---|---|---|---|
| MiniLM | 0.503 (cal02) | 0.426 (cal05) | 0.077 |
| EmbeddingGemma | 0.603 (cal01) | 0.406 (cal04) | 0.197 |

Observations:
- The ranking difference comes from one case: for cal01, MiniLM ranks
  `invoice-corrections-1` (shared words, but it only points to another
  policy) first; EmbeddingGemma ranks the answering paragraph
  `billing-refunds-0` first.
- For cal03 both models rank the right document first but the paragraph
  holding "exponential backoff" second (term coverage@1 = 0): k = 1 is too
  small.
- k = 3 reaches recall and term coverage of 1.00; k = 5 adds nothing and
  lowers precision from 0.67 (the ceiling for 2-paragraph documents) to
  0.47. This supports k = 3 (ADR 0012).
- For cal04 ("extend my subscription"), EmbeddingGemma retrieves
  `programme-extensions-0` (assignment deadline extensions) at 0.406: a
  word-level trap that also affects a semantic model.

## Options considered
1. **EmbeddingGemma** – better ranking (MRR@3 1.00 vs 0.83) and a margin
   about 2.5 times wider between supported and unsupported questions.
2. **MiniLM** – lighter (load ~13 s vs ~16 s; embedding 0.3 s vs 2.4 s);
   worse ranking on cal01 and a narrow margin.

## Decision
EmbeddingGemma for the rest of the experiment. MiniLM remains the baseline
reported in the final evaluation.

## Rationale
The wider margin matters most for the next step (the abstention rule);
better ranking puts the evidence first. The extra cost is negligible for
this corpus.

## Consequences
- Scores from different models are not comparable in absolute terms; the
  margin is compared within each model.
- Evidence is consistent but not conclusive: the ranking gain depends on one
  question and the margin on six points.
