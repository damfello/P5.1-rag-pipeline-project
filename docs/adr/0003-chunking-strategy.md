# 0003. Chunking strategy

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The retriever searches chunks, not documents. The chunk boundary decides
what evidence can be retrieved together, how precise a citation is, and what
is lost when a chunk is filtered for safety.

Measured corpus (`data/knowledge_base/`): 10 Markdown documents, each a
`# Title` followed by 2-3 paragraphs; 22 paragraphs of 24-43 words (median
33); 45 sentences (15.7 words on average); no subheadings or lists; 705 words
in total. In this corpus
each paragraph covers one sub-topic (e.g. `billing-refunds`: eligibility and
what to send / review time / out-of-scope requests). The prompt-injection
example sits alone in paragraph 2 of `retrieved-content-safety`.

## Options considered
1. **Paragraph chunks with a word-window fallback** (22 chunks) – keeps the
   author's units of meaning together; the safety filter can drop only the
   injection paragraph. Cons: uneven sizes; a very long paragraph needs a
   fallback split.
2. **Fixed word windows ignoring paragraphs** (e.g. 40 words, overlap 10;
   ~24 chunks) – generic and uniform. Cons: cuts sentences and separates
   conditions from consequences.
3. **Whole document** (10 chunks) – simplest. Cons: filtering the injection
   removes all of `retrieved-content-safety`, the source that answers the
   safety question; top-3 returns 30 % of the corpus; coarse citations.
4. **Sentences** (45 chunks) – precise vectors. Cons: sentences lose their
   referent ("The requester must provide..." without the condition it
   belongs to); top-3 returns disconnected fragments.

## Decision
Option 1.

- A paragraph is a block separated by a blank line. Single line breaks inside
  a paragraph are editor wrapping and become spaces.
- Each document is processed separately: a chunk never mixes documents.
- A paragraph with at most `MAX_WORDS = 100` words becomes one chunk.
- A longer paragraph is **replaced** by windows of 100 words with
  `OVERLAP_WORDS = 20` (step 80). The full paragraph is not stored as well.
- Chunk metadata: `chunk_id` (`<document_id>-<position>`), `document_id`
  (file name stem, the citation ID), `title`, `position` (0-based, restarts
  per document, continues through windows) and `text`.

## Rationale
Paragraphs match how this corpus is written: one sub-topic each, and a
condition stays in the same chunk as its requirement. Isolating the injection
paragraph lets the safety filter remove it without losing the rest of the
safety guidance. The fallback exists because the brief requires splitting
long documents and because embedding models truncate long inputs silently
(MiniLM accepts 256 tokens, about 190 words). 100 words is about 130 tokens,
about twice the longest current paragraph; 20 words of overlap is about
1.3 average sentences, so a typical sentence cut at a window edge appears
whole in the next window. Today the fallback never triggers (longest paragraph: 43
words).

## Consequences
- 22 chunks for the current corpus; a test pins this number so corpus or
  rule changes are noticed.
- The window counts words, not model tokens, and can still cut mid-sentence.
- Validate with `recall@3` and MRR on `calibration.json` once retrieval
  exists; revisit `MAX_WORDS` when the embedding model is chosen.
- Sentence-level search with paragraph context ("small-to-big") is compared
  against this strategy as an experiment: see ADR 0005.

*Erratum (2026-12-08): the first version stated 49 sentences; the corpus has
45. Counts above are corrected.*

## Comparison with the reference solution (after Milestone 1)
Same approach: paragraph chunks with a word-window fallback. The reference
uses 90 words with 15 of overlap (ours: 100/20); neither triggers on this
corpus. It splits paragraphs on an exact blank line (`"\n\n"`); ours also
accepts blank lines that contain spaces. It avoids a last window made only of
overlap by shortening the `range`; ours stops once a window reaches the end.
