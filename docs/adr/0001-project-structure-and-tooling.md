# 0001. Project structure and tooling

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The repository was created from the course template. It contains the data,
the brief (`project-description.md`) and a complete reference implementation
in `solution/`. We must build our own RAG pipeline and an evaluation report.
The brief suggests a simple layout (`src/` with ingestion, retrieval,
generation and evaluation modules, plus `tests/` and `reports/`).

Our standard Copier template (`mlops-project-template` v0.5.0) targets tabular
ML: data contracts with pandera, feature building, training, MLflow promotion
and a FastAPI service. Most of those stages have no counterpart in a RAG
pipeline, and the template would conflict with the course's `pyproject.toml`
and `uv.lock`.

## Options considered
1. **Course layout plus a minimal subset of our workflow** – an installable
   package `src/northstar_rag/` with the four modules from the brief, `tests/`,
   `reports/`, ADRs, `CLAUDE.md`, ruff and a single `poe check` command.
   Pros: matches what reviewers expect, little code, keeps our discipline.
   Cons: no CI or Docker yet.
2. **Apply the Copier template on top** – pros: CI, Docker, mypy and the
   blueprint come for free. Cons: most generated code is irrelevant to RAG
   and must be deleted; dependency files clash with the course lock file.
3. **Mirror the structure of `solution/`** – pros: proven design. Cons: we copy
   the shape without owning the reasons; more modules than the brief needs.

## Decision
Option 1.

- Package: `src/northstar_rag/` (src layout), installed in editable mode by
  `uv sync` through a `hatchling` build backend.
- Modules are added one at a time as each milestone needs them.
- Tooling: `ruff` (lint + format) and `poethepoet` tasks; `uv run poe check`
  runs lint and our tests.
- `solution/` is reference code we do not modify: it is excluded from ruff,
  and its tests are not part of `poe check` (run them with
  `uv run pytest solution/tests`).
- `data/` is also excluded from ruff: ruff formats Markdown, so `poe format`
  could otherwise rewrite the source documents the brief requires unchanged.

## Rationale
The goal is to learn how a RAG system is built, so the structure should follow
the problem (ingest → retrieve → generate → evaluate), not a tabular ML
lifecycle. The src layout means tests import the installed package, the same
way any user of the code would, which catches packaging mistakes early.
One `check` command keeps the "tests stay green" rule cheap to follow.

## Consequences
- Easier: small reviewable increments; a clear map from milestone to module.
- Harder: CI, type checking (mypy) and containerisation are not set up.
  Revisit after Milestone 3 if we want the project to be portfolio-ready.
- `uv sync` installs the course's full dependency set, including PyTorch with
  CUDA wheels (several GB). This comes from the course lock file; revisit if
  install time becomes a problem.
