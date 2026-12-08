# 0006. Sentence splitting

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The small-to-big strategy (ADR 0005) needs sentence boundaries inside each
paragraph chunk. The corpus was checked for hazards: no abbreviations
("e.g.", "Dr."), no decimal numbers, no periods inside the backtick-quoted
strings. It has 45 sentences.

## Options considered
1. **Regular expression** `(?<=[.!?])\s+` – split after `.`, `?` or `!`
   followed by whitespace. Pros: no dependency, transparent, correct on this
   corpus. Cons: wrong on abbreviations and decimals ("e.g. this", "3.5 days").
2. **NLTK punkt** – statistical boundary model. Pros: handles abbreviations.
   Cons: new dependency plus a data download.
3. **spaCy** – full NLP pipeline. Pros: most robust. Cons: large dependency
   plus a model download.

## Decision
Option 1, in `northstar_rag.ingestion.split_sentences`.

## Rationale
The corpus is small, controlled and free of the patterns that break the
regex. A test pins the 45 sentences and checks that the sentences of each
paragraph rebuild its exact text, so a corpus change that breaks the rule
is noticed.

## Consequences
- Any corpus change makes the pinned sentence-count test fail, which forces
  a review of this rule. If new documents contain abbreviations or decimals,
  NLTK punkt is the next candidate.
