# 0004. Document and chunk contract

- **Status:** Accepted (amended by 0005: chunks gain a required `parent_id`)
- **Date:** 2026-12-08

## Context
Every chunk must carry at least `document_id`, title and position so that an
answer can cite its evidence. The same records are later stored as vector
store payloads and written to evaluation reports. Malformed input (a file
without a title, an empty body, a file name that cannot be cited) should fail
loudly at ingestion, not as a confusing error during retrieval.

## Options considered
1. **Pydantic `BaseModel`, frozen** – declarative validation, built-in JSON
   serialisation, already a project dependency. Cons: slightly slower than
   plain classes (irrelevant at this size).
2. **`dataclass`, frozen** – standard library only. Cons: validation written
   by hand in `__post_init__`; JSON serialisation needs extra code.
3. **`dict`** – no setup. Cons: no types, no validation, typos in keys fail
   late.

## Decision
Option 1: `Document` and `Chunk` are frozen Pydantic models in
`northstar_rag.ingestion`.

Contract rules:
- `document_id`: lowercase letters, digits and single hyphens
  (`^[a-z0-9]+(-[a-z0-9]+)*$`), so `[document-id]` citations parse reliably.
- `title` and `text`: non-empty after stripping whitespace.
- `position`: integer `>= 0`.
- A source file must start with a `# Title` line.
- Records are immutable (`frozen=True`): once built, a chunk cannot be
  changed by later pipeline steps.

## Rationale
This plays the role of a data contract (like pandera in a tabular project):
bad input is rejected at the boundary with a clear message, and tests prove
the rejection. Pydantic's `ValidationError` is a `ValueError`, so callers
handle one error type for all ingestion problems.

## Consequences
- Adding a field to chunks is a deliberate change to the contract and its
  tests.
- Payload and report serialisation can use `model_dump()` directly.

## Comparison with the reference solution (after Milestone 1)
The reference also uses Pydantic models, but they are not frozen, do not
restrict `document_id` to citable characters, do not strip whitespace and
have no `parent_id`. It rebuilds chunks from Qdrant payloads by casting
fields; ours validates the payload through the `Chunk` contract again.
