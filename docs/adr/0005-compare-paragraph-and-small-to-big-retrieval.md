# 0005. Compare paragraph and small-to-big retrieval

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
ADR 0003 indexes one vector per paragraph. A paragraph vector averages 2-3
sentences, so a question that matches one sentence closely may score lower
than expected. We want to measure whether searching with sentence vectors
improves retrieval, and how it affects the final answers.

Two sentence-based techniques exist. Both search with sentence vectors; they
differ in the context passed to generation:
- **Small-to-big (parent document):** pass the paragraph that contains the
  matching sentence.
- **Sentence window:** pass the matching sentence plus N neighbouring
  sentences (N = 1 here), which can cross into the next paragraph.

## Options considered
1. **Paragraphs vs small-to-big** – both strategies pass paragraphs to the
   generator, so only the search unit changes (one variable).
2. **Paragraphs vs sentence window (±1)** – changes the search unit and the
   context unit at once; a difference in metrics cannot be attributed to
   either. In this corpus (mostly 2-sentence paragraphs) the window often
   mixes two sub-topics.
3. **All three strategies** – more learning material, but more code and
   more noise with only 3 supported calibration questions.

## Decision
Option 1. Two indexing strategies share one retrieval path:

| Strategy | Indexed (search) unit | Context unit (`parent_id`) |
|---|---|---|
| `paragraph` | paragraph chunk (ADR 0003) | the chunk itself |
| `small_to_big` | sentence of a paragraph chunk | that paragraph chunk |

- The chunk contract (ADR 0004) gains a required `parent_id`. Paragraph
  chunks point to themselves; sentence chunks point to their paragraph.
- Sentence chunk IDs are `<parent_id>-s<i>` (e.g. `billing-refunds-0-s1`);
  `position` is the sentence order within the document.
- Retrieval (to be built): search → map hits to `parent_id` → drop duplicate
  parents → keep the first `k` parents. `k` therefore counts context units
  in both strategies.

Experiment protocol:
- Same embedding model, same `k`, same generator for both strategies.
- The evidence threshold is calibrated **per strategy**: sentence and
  paragraph vectors produce different score distributions.
- The strategy and its settings are chosen on `calibration.json` and frozen;
  both strategies are then reported on `questions.json`.

## Rationale
Keeping the context unit fixed isolates the effect of the search unit, so
any change in `recall@k`, MRR or answer metrics has one explanation. A single
retrieval path (always map to `parent_id`) avoids two diverging pipelines.

## Consequences
- 45 sentence chunks are embedded in addition to the 22 paragraph chunks
  (each strategy builds its own index).
- The safety filter must check the **parent** text passed to generation, not
  only the matching sentence: a clean sentence (e.g.
  `retrieved-content-safety-1-s1`) belongs to the paragraph that contains the
  injection example.
- With 3 supported calibration questions, one question changes recall by
  33 points: the comparison is illustrative, not statistically conclusive.
- A sentence taken from a fallback window (ADR 0003) can start mid-sentence;
  no current paragraph is long enough to trigger this.
