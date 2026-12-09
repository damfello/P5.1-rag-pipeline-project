# Architecture Decision Records (ADR)

An ADR is a short note that captures **one** important decision: the context,
the options considered, what was chosen and why. Months later it answers
"why is it built like this?".

## When to write one
- Choosing a tool, model, data store or evaluation method.
- Choosing a parameter that changes system behaviour (chunk size, `top_k`,
  evidence threshold, prompt rules).
- Deviating from the project brief or from the reference solution.

## How
1. Copy `0000-adr-template.md` to `NNNN-short-title.md` (next number).
2. Fill it in; status starts as `Proposed`, becomes `Accepted` once decided.
3. Never delete an ADR: if a decision changes, write a new one that
   *supersedes* the old one.

## Index

| ADR | Title | Status |
|---|---|---|
| [0001](0001-project-structure-and-tooling.md) | Project structure and tooling | Accepted |
| [0002](0002-use-of-the-reference-solution.md) | Use of the reference solution | Accepted |
| [0003](0003-chunking-strategy.md) | Chunking strategy | Accepted |
| [0004](0004-document-and-chunk-contract.md) | Document and chunk contract | Accepted (amended by 0005) |
| [0005](0005-compare-paragraph-and-small-to-big-retrieval.md) | Compare paragraph and small-to-big retrieval | Accepted |
| [0006](0006-sentence-splitting.md) | Sentence splitting | Accepted |
| [0007](0007-embedding-models.md) | Embedding models | Accepted |
| [0008](0008-title-in-embedding-text.md) | Title in the embedding text | Accepted |
| [0009](0009-vector-store.md) | Vector store | Accepted |
| [0010](0010-in-memory-index.md) | In-memory index rebuilt by every command | Accepted |
| [0011](0011-run-configuration-via-cli-options.md) | Run configuration via command options | Accepted |
| [0012](0012-retrieval-k-and-candidates.md) | Retrieval: k contexts from k × 5 candidates | Accepted |
| [0013](0013-retrieval-metrics.md) | Retrieval metrics | Accepted |
| [0014](0014-embedding-model-selected.md) | Embedding model selected: EmbeddingGemma | Accepted |
| [0015](0015-chunking-strategy-selected.md) | Chunking strategy selected: paragraphs | Accepted |
| [0016](0016-prompt-injection-filter.md) | Prompt-injection filter | Accepted |
| [0017](0017-abstention-rule.md) | Abstention rule: threshold on the best safe context | Accepted (second layer deferred by 0020) |
| [0018](0018-extractive-generator.md) | Extractive generator (no-key baseline) | Accepted |
| [0019](0019-citation-validation-and-answer-statuses.md) | Citation validation and answer statuses | Accepted |
| [0020](0020-deferred-second-abstention-layer-and-llm.md) | Deferred: second abstention layer and provider-backed generation | Accepted |
| [0021](0021-frozen-configuration.md) | Frozen configuration file | Accepted |
| [0022](0022-answer-metrics-rubric.md) | Answer metrics rubric | Accepted |
