# 0021. Frozen configuration file

- **Status:** Accepted
- **Date:** 2026-12-09

## Context
The brief requires choosing retrieval and abstention settings on
`calibration.json`, freezing them, and only then evaluating
`questions.json`. ADR 0011 left the freeze mechanism open. The final report
also compares the selected system with baselines (ADR 0005, ADR 0007), so
those configurations must be fixed before the final questions are seen too.

## Options considered
1. **A versioned file, `configs/frozen.toml`** – read by `evaluate` and copied
   into every result; the freeze is a git commit of that file.
2. **Change the CLI defaults in code** – simpler, but the freeze is hidden
   among other code changes.

## Decision
Option 1 (TOML, read with the standard-library `tomllib`):

- `selected = "gemma-paragraph"`: EmbeddingGemma, paragraphs, k = 3,
  min score 0.50.
- Baselines, frozen at the same time with thresholds from the same method
  (middle of each configuration's own calibration gap, ADR 0017):
  `minilm-paragraph` (0.46, gap 0.426 → 0.503) and `gemma-small-to-big`
  (0.51, gap 0.404 → 0.613).
- Generation: extractive, at most 2 sentences.
- `evaluate --run NAME` picks a run (default: the selected one) and labels
  baselines as such in its output.

## Rationale
An explicit file makes the freeze reviewable and its history auditable.
Calibrating each baseline with the same rule keeps the comparison fair: a
threshold tuned for one model's score scale would handicap another model.

## Consequences
- Any change to `configs/frozen.toml` after the final run must be explained
  in a new ADR and the final evaluation repeated.
- The SHA-256 of the file is stored in every evaluation trace. The first
  version hashed raw bytes, so the final runs on a Windows checkout (CRLF)
  recorded `dcf671f19a44...` while the committed LF file hashes to
  `593bf122d649...` (same content). The hash now normalises line endings.
