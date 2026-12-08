# 0013. Retrieval metrics

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
We must compare embedding models (ADR 0007), strategies (ADR 0005) and k
(ADR 0012) on retrieval alone, before generation exists. Each evaluation
case has `expected_sources` (document IDs) and `required_terms` (key terms
the answer needs); cases with `should_abstain: true` have neither.

A first manual run showed why document-level metrics alone are not enough:
for cal01 with MiniLM + paragraphs, the expected document appeared at rank 2
(`billing-refunds-2`, about escalations) while the paragraph that holds the
answer (`billing-refunds-0`) was at rank 3.

## Options considered
1. **Document level only** – `recall@k`, `precision@k`, MRR on
   `document_id`. Standard, but blind to "right document, wrong paragraph".
2. **Document level + term coverage@k** – also the fraction of
   `required_terms` found in the text of the top-k contexts. Detects whether
   the facts needed actually reach the generator. Cons: literal matching
   misses synonyms (the terms here are taken from the corpus wording).
3. **LLM-as-judge context metrics** (RAGAS style) – no labels needed. Cons:
   API key, non-deterministic, paid.

## Decision
Option 2, in `northstar_rag.retrieval_metrics`, for cut-offs k = 1, 3, 5
from a single retrieval of 5 contexts. For supported cases:

- `recall@k` = expected documents found in the top k / expected documents.
- `precision@k` = top-k contexts from an expected document / k.
- `MRR@k` = mean of 1 / rank of the first context from an expected document
  (0 if none in the top k).
- `term coverage@k` = required terms found (case-insensitive, whitespace
  normalised) in the concatenated top-k context texts / required terms.

Every case, including `should_abstain` ones, reports its top score; those
scores feed the abstention decision.

The case file is validated on load (`northstar_rag.cases`): unique IDs; a
supported case needs at least one expected source and one required term; a
`should_abstain` case has none.

Until settings are frozen, these metrics are computed on
`calibration.json` only.

## Rationale
Term coverage measures what the generator receives, which is what matters
for the answer. One retrieval at k = 5 gives all cut-offs consistently: the
first 3 of 5 contexts are the same as a k = 3 retrieval, because both take
the first distinct parents from the same ranked candidates (in this corpus a
paragraph has at most 3 sentences, so the first 15 candidates always
contain at least 5 distinct parents).

## Consequences
- With 2-3 paragraphs per document, the maximum `precision@3` is about
  0.67 and `precision@5` about 0.40 for one-document questions: compare
  configurations with each other, not with 1.0.
- With 3 supported calibration questions, one question moves an average by
  0.33: results are illustrative, not statistically conclusive.
