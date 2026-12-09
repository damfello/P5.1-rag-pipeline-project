# 0020. Deferred: second abstention layer and provider-backed generation

- **Status:** Accepted
- **Date:** 2026-12-09

## Context
ADR 0017 anticipated a second abstention layer at generation time (the
context exists but does not answer the question, as in the cal04 trap).
Provider-backed generation (Gemini) is optional in the brief.

No should-abstain calibration case passes the first layer (best score
0.406 < 0.50), so calibration provides no example of what a second-layer
threshold should reject; it can only show how low it must stay to keep
supported answers.

## Options considered
Second layer:
1. **Not now** – keep the 0.50 threshold only; report the best sentence
   score with every answer and in the evaluation trace.
2. **Sentence-score threshold** – an uncalibrated value that could make the
   system abstain on good questions without us knowing.

Provider-backed generation:
1. **Not now** – finish the required deliverables with the deterministic
   extractive generator.
2. **Gemini now** – structured prompt separating instructions from
   evidence, semantic abstention, fake-LLM tests, API key in `.env`;
   non-deterministic evaluation and more time.

## Decision
Option 1 for both.

## Rationale
An uncalibrated threshold would be a guess presented as a safeguard. The
deterministic generator keeps the whole evaluation reproducible; the
pipeline (ADR 0019) already validates citations for any future generator.

## Consequences
- A trap question scoring at or above 0.50 receives an extractive answer;
  the final evaluation will show whether this happens.
- Recommendations for the report: calibrate a second layer once
  should-abstain questions that pass the first layer are collected; add an
  optional Gemini generator behind the same pipeline.
