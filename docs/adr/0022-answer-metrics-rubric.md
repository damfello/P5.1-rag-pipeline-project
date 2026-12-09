# 0022. Answer metrics rubric

- **Status:** Accepted
- **Date:** 2026-12-09

## Context
The brief asks for retrieval quality, answer relevance, faithfulness and
decision accuracy, with relevance and faithfulness defined by a documented
rubric. Generation is extractive and deterministic (ADR 0018, ADR 0020).

## Options considered
1. **Deterministic rubric** based on the labels (`required_terms`) and on
   the retrieved text.
2. **LLM as judge** – needs an API key and is not deterministic; provider
   use was deferred (ADR 0020).

## Decision
Option 1, in `northstar_rag.evaluation`, computed per case on the pipeline
output (k = 3 contexts):

- **Decision accuracy** (all cases): correct when the status is `answered`
  for a supported case, or anything else for a should-abstain case.
- **Retrieval** (supported cases): `recall@3`, `MRR@3` and term coverage@3
  as defined in ADR 0013.
- **Answer relevance** (supported cases): fraction of `required_terms` found
  in the answer text (case-insensitive, whitespace-normalised); 0 if the case
  was not answered.
- **Faithfulness** (answered cases): the answer is split into
  `sentence [citation]` pairs; a pair is faithful when the sentence appears
  verbatim (normalised) in a retrieved context of the cited document.
  Faithfulness = faithful pairs / pairs.
- **Citation validity** (cases that reached generation): share not rejected
  as `invalid_citations` (ADR 0019).

## Rationale
The labels already state what a good answer must contain, and the
extractive generator copies sentences, so verbatim support is the right
faithfulness test. It would also expose an LLM that paraphrases beyond its
sources.

## Consequences
- Extractive faithfulness is 1.00 by construction; the metric matters as a
  regression check and for a future generator.
- Relevance counts terms, not fluency: a correct answer that uses synonyms
  of a required term scores lower.

## Comparison with the reference solution (after Milestone 3)
The reference uses the same literal definitions for answer relevance and
faithfulness, and adds HitRate@k and "citation correctness" against the
expected sources. Our citation validity checks against the retrieved
documents instead.
