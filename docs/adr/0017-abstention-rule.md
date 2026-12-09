# 0017. Abstention rule: threshold on the best safe context

- **Status:** Accepted (second layer deferred by 0020)
- **Date:** 2026-12-08

## Context
Retrieval always returns k contexts, even for questions the knowledge base
cannot answer. The business metric is decision accuracy (answer supported
questions, abstain on unsupported ones). Calibration data with the selected
configuration (EmbeddingGemma + paragraphs, ADR 0014/0015), best safe
context score per question:

| Case | Should abstain | Best score |
|---|---|---|
| cal06 | yes | 0.221 |
| cal05 | yes | 0.402 (shares "refund") |
| cal04 | yes | 0.406 (`programme-extensions-0`: "extend") |
| cal01 | no | 0.603 |
| cal02 | no | 0.629 |
| cal03 | no | 0.734 |

Any threshold in (0.406, 0.603] separates the six cases.

## Options considered
Rule form:
1. **Threshold on the best safe context** – abstain if the best context
   scores below τ; otherwise pass all k contexts. Keeps secondary evidence.
2. **Threshold on every context** – drop contexts below τ; abstain if none
   remain. Removes filler context but may drop the second document of a
   two-document question (q09, q13); calibration has no such question, so
   that risk cannot be measured.

Threshold value:
- 0.41 (just above the highest unsupported score) – answers more, risks
  answering without evidence on new questions.
- **0.50 (middle of the gap)** – margins of about 0.10 on both sides.
- 0.60 (just below the lowest supported score) – cautious, risks needless
  abstentions.

## Decision
Option 1 with `τ = 0.50` (`MIN_SCORE`, exposed as `--min-score`), in
`northstar_rag.abstention`:

- `blocked` – the question contains an injection attempt (ADR 0016).
- `abstain` – no safe context, or the best safe context scores below τ.
- `proceed` – otherwise; the generator receives the k safe contexts.

A context exactly at τ proceeds.

## Rationale
With six calibration points, the middle of the gap leaves equal room for
error in both directions (maximum margin). Rule 1 cannot remove evidence a
two-document answer needs.

## Consequences
- τ = 0.50 is calibrated only for EmbeddingGemma + paragraphs: scores from
  other models or strategies are on different scales and need their own
  calibration (pass `--min-score`).
- Calibration decision accuracy is 6/6 by construction; the frozen
  evaluation on `questions.json` is the real test.
- A high score does not prove the policy applies (cal04). Generation adds a
  second abstention layer when the context does not answer the question.

## Outcome and comparison with the reference solution (after Milestone 3)
On `questions.json` the rule abstained correctly on all 3 unsupported cases
(best scores 0.257 or lower) but rejected q09, a two-document question whose
evidence was retrieved (best score 0.474): the unmeasurable risk noted above.
The reference uses a low per-hit threshold (0.30) plus a lexical and topic
guard in the generator, and answers q09. A permissive first layer needs a
second layer; see ADR 0020 and the report's recommendations.
