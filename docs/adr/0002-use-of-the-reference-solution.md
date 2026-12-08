# 0002. Use of the reference solution

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
`solution/` contains a working implementation of the whole project, including
its evaluation report. Reading it before building is fast, but it anchors our
design choices and turns decisions into copying.

## Options considered
1. **Build first, then compare** – design and build each milestone ourselves,
   then read the matching reference modules and record the differences.
   Pros: we own every decision; differences become learning material.
   Cons: slower; we may repeat mistakes the reference already avoids.
2. **Read the reference before each step** – pros: fastest path to a working
   system. Cons: strong anchoring; few real decisions left to make.
3. **Ignore it** – pros: fully independent work. Cons: loses a useful
   benchmark for our design and results.

## Decision
Option 1.

## Rationale
The project is a learning exercise. Making a decision and then seeing a
different, defensible choice teaches more than reading the answer first.
The reference stays useful as a benchmark: its report gives a target for
our metrics, and its tests show cases worth covering.

## Consequences
- At the end of each milestone we compare with `solution/` and write the
  notable differences in the related ADRs (or a new ADR if we change course).
- We do not copy code from `solution/` without an explicit decision to do so.
