# Northstar Support RAG Pipeline

A local-first retrieval-augmented generation (RAG) assistant for the fictional
Northstar support team. It answers questions only from the approved knowledge
base, cites every claim as `[document-id]`, abstains when the evidence is
not enough, and ignores instructions hidden in retrieved documents. It runs
without any API key.

- **Evaluation report:** [reports/evaluation_report.md](reports/evaluation_report.md)
  (includes the answers to the submission questions, section 11)
- **Design decisions:** 22 ADRs in [docs/adr/](docs/adr/README.md)
- **Assignment brief:** [project-description.md](project-description.md)

## Results on the final questions

| Metric (16 cases) | Selected system | MiniLM baseline | Small-to-big baseline |
|---|---|---|---|
| Decision accuracy | **0.94** | 0.94 | 0.94 |
| Recall@3 / MRR@3 | **0.96 / 1.00** | 1.00 / 0.95 | 0.96 / 1.00 |
| Answer relevance | **0.85** | 0.77 | 0.85 |
| Faithfulness / citation validity | **1.00 / 1.00** | 1.00 / 1.00 | 1.00 / 1.00 |

The one wrong decision (q09, a two-document question) and the incomplete
answers are analysed in the report.

## How it works

```mermaid
flowchart TD
    KB["10 Markdown documents"] --> CH["Paragraph chunks<br>with metadata"]
    CH --> EM["EmbeddingGemma<br>title + text"]
    EM --> QD["Qdrant in memory"]
    Q["Question"] --> S1{"Injection in<br>the question?"}
    S1 -->|yes| BL["blocked"]
    S1 -->|no| RT["Retrieve 15 candidates,<br>keep 3 safe parents"]
    QD --> RT
    RT --> TH{"Best score<br>>= 0.50?"}
    TH -->|no| AB["abstained"]
    TH -->|yes| GE["Extractive answer:<br>2 cited sentences"]
    GE --> CV{"Citations valid?"}
    CV -->|yes| AN["answered"]
    CV -->|no| IC["invalid_citations"]
```

| Step | Choice | ADR |
|---|---|---|
| Chunking | One chunk per paragraph; long paragraphs become 100-word windows (20 overlap) | 0003 |
| Embeddings | `google/embeddinggemma-300m` (pinned revision), title + text | 0007, 0008, 0014 |
| Vector store | Qdrant local mode, in memory, rebuilt by every command | 0009, 0010 |
| Retrieval | k = 3 parent contexts from 15 candidates | 0012 |
| Safety | Attack-phrase filter on the question and on every retrieved parent | 0016 |
| Abstention | Best safe context must score at least 0.50 (calibrated) | 0017 |
| Generation | Deterministic extractive: 2 most similar sentences, each cited | 0018 |
| Validation | Citations parsed from the answer must come from retrieved documents | 0019 |
| Freeze | `configs/frozen.toml` (selected run and baselines) | 0021 |

## Setup from a fresh environment

Requirements: [uv](https://docs.astral.sh/uv/getting-started/installation/)
0.13.5 or newer, Python 3.13.17 or a newer 3.13 patch (see
[`.python-version`](.python-version)), git. Tested on Linux and on Windows
(Git Bash).

1. Clone and install (creates `.venv/`; on Linux PyTorch may pull large CUDA
   wheels):

   ```bash
   git clone git@github.com:damfello/P5.1-rag-pipeline-project.git
   cd P5.1-rag-pipeline-project
   uv sync
   ```

2. Check that everything passes (116 tests, no model download needed):

   ```bash
   uv run poe check
   ```

3. Give the machine access to EmbeddingGemma (once). Accept Google's licence
   at <https://huggingface.co/google/embeddinggemma-300m>, create a **Read**
   token at <https://huggingface.co/settings/tokens>, then:

   ```bash
   uv run hf auth login
   ```

   The first run downloads about 1.2 GB (MiniLM, used by a baseline, about
   90 MB) into the Hugging Face cache. The token stays in that cache, never in
   the repository. No `.env` file or LLM API key is needed.

## Commands

Every command rebuilds the index in memory from `data/knowledge_base/`. Use
`uv run northstar-rag <command> --help` for all options. The selected
configuration is `--model embeddinggemma --strategy paragraph` with the
defaults `--k 3 --min-score 0.5`.

```bash
# Milestone 1: rebuild the index, print chunk counts and a sample chunk
uv run northstar-rag index --model embeddinggemma

# Inspect retrieval for a question (no answer generated)
uv run northstar-rag search "How quickly does a password reset link expire?" --model embeddinggemma

# Milestone 2: a supported cited answer, and an unsupported question that abstains
uv run northstar-rag ask "How quickly does a password reset link expire?" --model embeddinggemma
uv run northstar-rag ask "Where can I find the cafeteria menu for next week?" --model embeddinggemma

# Retrieval-only metrics on calibration (recall@k, precision@k, MRR, term coverage)
uv run northstar-rag eval-retrieval --model embeddinggemma

# Milestone 3: end-to-end evaluation of a frozen run (writes reports/results/)
uv run northstar-rag evaluate                                                  # calibration
uv run northstar-rag evaluate --cases data/evaluation/questions.json           # selected run
uv run northstar-rag evaluate --run minilm-paragraph --cases data/evaluation/questions.json
uv run northstar-rag evaluate --run gemma-small-to-big --cases data/evaluation/questions.json
```

Development: `uv run poe check` (lint, format check, tests) before every
commit, `uv run poe format` to fix formatting. Reference solution tests:
`uv run pytest solution/tests`.

## Repository layout

```text
src/northstar_rag/
  ingestion.py          load documents, paragraph and sentence chunks (contract)
  embeddings.py         EmbeddingGemma / MiniLM with explicit templates
  store.py              Qdrant vector store
  indexing.py           build the index for one configuration
  retrieval.py          k safe contexts from k x 5 candidates
  safety.py             prompt-injection filter
  abstention.py         answer / abstain / blocked decision
  generation.py         extractive generator
  pipeline.py           retrieve -> decide -> generate -> validate citations
  retrieval_metrics.py  retrieval metrics at several cut-offs
  cases.py              evaluation case contract
  config.py             frozen configuration loader
  evaluation.py         end-to-end metrics, Markdown and JSON results
  cli.py                the northstar-rag command
tests/                  116 tests, no downloads (test embedder and fakes)
configs/frozen.toml     the frozen configuration
reports/                evaluation report and generated results
docs/adr/               architecture decision records
data/                   knowledge base and question sets (unchanged)
solution/               course reference implementation (unchanged)
```

## Acceptance checklist

| Milestone | Item | Where |
|---|---|---|
| 1 | Unchanged documents, real vector index | `index` command, ADR 0009 |
| 1 | Chunk-count summary and sample chunk with metadata | `index` output |
| 1 | Command that rebuilds the index | every command (ADR 0010) |
| 2 | Supported cited answer and an abstaining unsupported question | `ask` examples above; report section 5 |
| 2 | Embedded instructions handled explicitly | ADR 0016; report section 8 |
| 2 | Tests for chunk metadata, retrieval, rejected fabricated citations | `tests/test_ingestion.py`, `test_retrieval.py`, `test_pipeline.py` |
| 3 | Settings selected with the calibration set | ADRs 0014, 0015, 0017, 0021 |
| 3 | All final cases through the same end-to-end pipeline | `evaluate` command, `reports/results/` |
| 3 | Report connecting failures and recommendations to evidence | [reports/evaluation_report.md](reports/evaluation_report.md) |
| 3 | Tests pass locally; reproducible setup and commands | this README |

## Course materials

- [project-description.md](project-description.md): the assignment.
- [solution/](solution/README.md): the course reference implementation,
  compared with this project in the report (section 9) and in the ADRs.
- Further reading: [RAG (Lewis et al., 2020)](https://arxiv.org/abs/2005.11401),
  [Sentence-BERT](https://arxiv.org/abs/1908.10084),
  [OWASP LLM Prompt Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html),
  [Qdrant local quickstart](https://qdrant.tech/documentation/quickstart/),
  [Ragas metrics](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/).
