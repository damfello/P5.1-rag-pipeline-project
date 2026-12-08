# 0008. Title in the embedding text

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Each chunk stores its document title as metadata (ADR 0004). The question
here is whether the text sent to the embedding model at indexing time
includes that title. Only that text shapes the vector, and so which chunk is
found; context passed to generation after retrieval does not.

Measured on the corpus: all 22 paragraph chunks share at least one word with
their title, but 11 of 45 sentence chunks (24 %) share none (e.g.
`privacy-data-1-s0`, "Before using a support message in an approved AI
workflow, redact names...", under "Handling Personal Information").

## Options considered
1. **Title + text for every chunk, in both strategies** – gives sentences
   their topic; matches EmbeddingGemma's documented document format. Cons:
   chunks of one document share the title words and look more alike.
2. **Text only for every chunk, title shown only to the generator** – each
   vector reflects only its chunk. Cons: the 11 "orphan" sentences are
   searched without their topic, handicapping `small_to_big`.
3. **Title only for sentence chunks** – fixes orphans but changes two
   variables between strategies, so the ADR 0005 comparison could no longer
   be interpreted.

Adding the title to the parent paragraph alone was also discussed: the
parent is not embedded in `small_to_big`, so it helps generation only.

## Decision
Option 1, for both strategies and both models. Explicit templates in code:

| Model | Document text | Query text |
|---|---|---|
| MiniLM | `{title}. {text}` | `{text}` |
| EmbeddingGemma | `title: {title} \| text: {text}` | `task: search result \| query: {text}` |

The templates are applied by our code and the library is called with
`prompt=""`, so no hidden prompt is added. The generator also receives the
title with each context chunk (Milestone 2), in both strategies.

## Rationale
Both strategies compete in their best version and are treated identically,
so the comparison still isolates the search unit. The orphan-sentence
problem is real and measured; the cost (more similar chunks within a
document) matters little because citations and recall are per document.

## Consequences
- Templates are unit-tested without downloading models.
- A title-on/title-off experiment remains possible later if needed.

## Comparison with the reference solution (after Milestone 1)
The reference also embeds title + text (`"{title}\n{text}"`) and embeds the
question as-is: the same choice as ours for MiniLM.
