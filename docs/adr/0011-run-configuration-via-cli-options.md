# 0011. Run configuration via command options

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The experiment has four configurations (2 embedding models x 2 chunking
strategies, ADR 0005 and ADR 0007); `top_k` and the evidence threshold will
follow. Every result must be traceable to the configuration that produced
it.

## Options considered
1. **Command options** (`--model`, `--strategy`) with defaults in code –
   each run states its configuration in the shell history and in its
   output. Cons: longer commands.
2. **Values in `.env`** (the course's approach) – shorter commands. Cons:
   switching experiments means editing `.env`, which makes it easy to lose
   track of which configuration produced which result; mixes parameters
   with secrets.
3. **`.env` defaults overridden by options** – most flexible. Cons: two
   places to check to know what ran; more code.

## Decision
Option 1, implemented with `click` (already a dependency) as the console
command `northstar-rag`.

- Defaults: `--model minilm`, `--strategy paragraph`.
- Every command prints the configuration it used (collection, strategy,
  model name and pinned revision).
- `.env` holds only secrets and machine-specific values (API keys).
- Settings chosen during calibration (Milestone 3) will be frozen in a
  versioned file; that is a separate decision.

## Rationale
This follows our standard (parameters separate from environment and
secrets) and makes every experimental run self-describing, which matters
more here than typing less.

## Consequences
- The CLI is a thin layer: the indexing logic lives in
  `northstar_rag.indexing` and is tested without the command line.
- Tests replace the embedder factory, so CLI tests never download models.

## Comparison with the reference solution (after Milestone 1)
The reference reads its settings from `.env` and adds two global options:
`--hash-smoke` (run the commands with the test embedder, no model download)
and `--min-score` (override the evidence threshold).
