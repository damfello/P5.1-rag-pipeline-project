# 0012. Retrieval: k contexts from k × 5 candidates

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Retrieval turns a question into the **k contexts** (parent paragraphs, ADR
0005) passed to the generator. Both strategies share one path: search the
collection, map each hit to its `parent_id`, drop repeated parents, keep the
first k. Three choices are needed: k, how many raw search hits
("candidates") to request, and how to score a parent reached through
several sentences.

Corpus facts: 8 of 10 documents have 2 paragraphs, 2 have 3. Two final
questions (q09, q13) need two documents.

## Options considered
k:
1. **k = 3** – covers two-document questions; for a one-document question
   at least 1 of 3 contexts is off-topic.
2. **k = 5** – higher chance the right paragraph arrives; at least 3 of 5
   contexts are off-topic, which invites mixing policies, buries the
   relevant text and costs more tokens.
3. **k = 1** – no noise, but cannot answer q09 or q13.

Candidates requested from Qdrant:
1. **Exactly k** – in `small_to_big`, several sentences of one paragraph
   collapse into one parent, leaving fewer than k contexts (unfair to that
   strategy).
2. **k × 5** – margin for duplicate parents and, later, for parents removed
   by the safety filter; scales to large corpora.
3. **All chunks** – exact here, does not scale.

## Decision
- `k = 3` by default, exposed as `--k` (ADR 0011).
- Request `k × 5` candidates (`CANDIDATE_FACTOR = 5`).
- A parent's score is the **maximum** score of its search units (its best
  sentence); `matched_chunk_id` records which unit produced it.
- Contexts are ranked 1..k by that score. If fewer than k distinct parents
  exist among the candidates, fewer contexts are returned (no padding).
- The safety filter (next step) will remove unsafe parents in the same loop,
  before counting towards k.

## Rationale
k = 3 balances coverage against noise for a corpus of 2-3 paragraph
documents. The candidate margin keeps both strategies on equal terms. The
maximum is standard: a paragraph is as relevant as its most relevant
sentence; a sum would favour long paragraphs with many weak matches.

## Consequences
- k = 1/3/5 will be compared with recall@k, precision@k and MRR at several
  cut-offs, then confirmed on answer metrics in Milestone 3.
- `search` prints the contexts for a question, so retrieval can be inspected
  with the real models before any generation exists.
