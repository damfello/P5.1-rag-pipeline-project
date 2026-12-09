# 0018. Extractive generator (no-key baseline)

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The brief requires answers generated from retrieved context only, with
citations such as `[billing-refunds]`, and a deterministic execution path
without API keys; provider-backed generation is optional.

Where the required terms of the supported calibration cases live:

| Case | Required terms | Sentence(s) holding them |
|---|---|---|
| cal01 | invoice number, payment references | `billing-refunds-0-s1` (both) |
| cal02 | identity verification / registered email | `account-mfa-0-s0` / `account-mfa-0-s1` |
| cal03 | exponential backoff | `technical-api-limits-1-s0` (second context) |

Two final questions (q09, q13) need evidence from two documents.

## Options considered
1. **Semantic sentence selection** – score every sentence of the safe
   contexts against the question with the selected embedding model and the
   same templates (ADR 0008); keep the best sentences. Handles paraphrase;
   a few extra embeddings per question.
2. **Lexical overlap** – rank sentences by shared content words. No model,
   transparent; brittle with synonyms.
3. **Best paragraph verbatim** – simplest; misses cal03, whose key fact is
   in the second context, and returns unneeded text.

## Decision
Option 1, `ExtractiveGenerator` in `northstar_rag.generation`:

- Candidates: the sentences of the k safe contexts (split with ADR 0006).
- Keep the `MAX_SENTENCES = 2` highest-scoring sentences, ordered by score.
- Answer: each sentence verbatim followed by its document citation, e.g.
  `The requester must provide ... second charge. [billing-refunds]`.
- No candidate sentences: the fixed abstention answer.
- Fixed messages: abstain – "I do not know from the approved knowledge
  base."; blocked – "I cannot help with that request: it contains
  instructions that I will not follow."
- The best sentence score is reported with every answer.

## Rationale
Two sentences cover cal02 and the two-document questions. Copying sentences
verbatim makes the answer faithful to its sources by construction; the
selection reuses the model already validated for retrieval.

## Consequences
- A second abstention layer (context does not answer the question) will be
  decided from the reported sentence scores. Note: no should-abstain
  calibration case passes the first layer, so calibration can only show
  how low the threshold must stay to keep supported answers.
- Extractive answers can read awkwardly (two sentences out of context);
  answer relevance is measured on required terms, not style.

## Outcome and comparison with the reference solution (after Milestone 3)
Faithfulness 1.00 on all 12 answers, but relevance 0.50 on q10 and q14: the
sentence holding a required term lost under the 2-sentence cap. The
reference returns the accepted passages of the single most lexically
supported source, which is longer but complete (relevance 1.00).
