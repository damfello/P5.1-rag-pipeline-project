"""Command line: `uv run northstar-rag --help` (ADR 0011)."""

import json
import textwrap
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import click

from .abstention import MIN_SCORE, decide
from .cases import load_cases
from .config import DEFAULT_CONFIG, load_frozen
from .embeddings import SPECS, Embedder, SentenceTransformerEmbedder, get_spec
from .evaluation import (
    RunSummary,
    evaluate_case,
    fmt,
    render_markdown,
    summarise,
    write_outputs,
)
from .generation import ExtractiveGenerator
from .indexing import BuiltIndex, IndexSummary, Strategy, build_index
from .pipeline import PipelineAnswer, RagPipeline
from .retrieval import CANDIDATE_FACTOR, DEFAULT_K, RetrievalResult, Retriever
from .retrieval_metrics import CaseRetrieval, averages
from .retrieval_metrics import evaluate_case as evaluate_retrieval_case
from .safety import SafetyEvent
from .store import VectorStore

model_option = click.option(
    "--model",
    type=click.Choice(sorted(SPECS)),
    default="minilm",
    show_default=True,
    help="Embedding model (ADR 0007).",
)
strategy_option = click.option(
    "--strategy",
    type=click.Choice([strategy.value for strategy in Strategy]),
    default=Strategy.PARAGRAPH.value,
    show_default=True,
    help="Search unit: paragraphs, or sentences mapped to paragraphs (ADR 0005).",
)
source_option = click.option(
    "--source",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=Path("data/knowledge_base"),
    show_default=True,
    help="Folder with the Markdown knowledge base.",
)
k_option = click.option(
    "--k",
    "k",
    type=click.IntRange(min=1),
    default=DEFAULT_K,
    show_default=True,
    help="Number of contexts to retrieve (ADR 0012).",
)

min_score_option = click.option(
    "--min-score",
    type=click.FloatRange(-1.0, 1.0),
    default=MIN_SCORE,
    show_default=True,
    help="Abstain if the best safe context scores below this (ADR 0017). "
    "Calibrated for embeddinggemma + paragraph only.",
)
cases_option = click.option(
    "--cases",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=Path("data/evaluation/calibration.json"),
    show_default=True,
    help="Labelled cases. Use calibration.json until settings are frozen.",
)


def make_embedder(model_key: str) -> Embedder:
    """Load the real model. Tests replace this function to avoid downloads."""

    return SentenceTransformerEmbedder(get_spec(model_key))


@contextmanager
def built_index(
    model: str, strategy: str, source: Path
) -> Iterator[tuple[VectorStore, Embedder, BuiltIndex, float, float]]:
    """Load the model and rebuild the in-memory index for one configuration."""

    started = time.perf_counter()
    embedder = make_embedder(model)
    loaded = time.perf_counter()
    store = VectorStore()
    try:
        built = build_index(store, embedder, Strategy(strategy), source, model)
        finished = time.perf_counter()
        yield store, embedder, built, loaded - started, finished - loaded
    finally:
        store.close()


def wrap(text: str) -> str:
    """Indented lines of 84 characters; never split a [citation] at a hyphen."""

    lines = textwrap.wrap(
        text, width=84, break_on_hyphens=False, break_long_words=False
    )
    return textwrap.indent("\n".join(lines), "   ")


def render_summary(summary: IndexSummary, load_s: float, build_s: float) -> str:
    lines = [
        f"Model loaded in {load_s:.1f} s; index rebuilt in {build_s:.1f} s "
        "(in memory).",
        f"  collection : {summary.collection}",
        f"  strategy   : {summary.strategy.value}",
        f"  model      : {summary.model_id}",
        f"  dimension  : {summary.dimension}",
        f"  documents  : {summary.documents}",
        f"  chunks     : {summary.indexed_chunks} indexed, "
        f"{summary.stored_points} stored in Qdrant",
        "Chunks per document:",
        *(
            f"  {document_id:<26} {count}"
            for document_id, count in sorted(summary.chunks_per_document.items())
        ),
        "Sample chunk:",
        json.dumps(summary.sample.model_dump(), indent=2),
    ]
    return "\n".join(lines)


def render_safety(events: list[SafetyEvent]) -> list[str]:
    return [
        f"SAFETY: removed {event.location} ({', '.join(event.patterns)})"
        for event in events
    ]


def render_decision(result: RetrievalResult, min_score: float) -> str:
    decision = decide(result, min_score)
    best = f"{result.contexts[0].score:.3f}" if result.contexts else "none"
    return f"DECISION: {decision.value} (best safe score {best}, min score {min_score})"


def render_contexts(
    summary: IndexSummary,
    question: str,
    k: int,
    result: RetrievalResult,
    min_score: float,
) -> str:
    lines = [
        f"Question   : {question}",
        f"collection : {summary.collection} | model: {summary.model_id}",
    ]
    if result.blocked:
        return "\n".join(
            [
                *lines,
                "BLOCKED: the question contains an injection attempt.",
                *render_safety(result.safety_events),
                render_decision(result, min_score),
            ]
        )
    lines += [
        f"k={k} | candidates={k * CANDIDATE_FACTOR} | contexts returned: "
        f"{len(result.contexts)}",
        *render_safety(result.safety_events),
        render_decision(result, min_score),
    ]
    for context in result.contexts:
        lines += [
            "",
            f"{context.rank}. {context.parent.chunk_id}  score={context.score:.3f}"
            f"  (matched {context.matched_chunk_id})",
            f"   {context.parent.title}",
            wrap(context.parent.text),
        ]
    return "\n".join(lines)


def render_answer(
    summary: IndexSummary, result: PipelineAnswer, min_score: float, generator: str
) -> str:
    answer = result.answer
    lines = [
        f"Question   : {result.question}",
        f"collection : {summary.collection} | model: {summary.model_id}",
        f"generator  : {generator}",
        *render_safety(result.retrieval.safety_events),
        render_decision(result.retrieval, min_score),
        f"STATUS: {result.status.value}",
        *(f"CITATION PROBLEM: {problem}" for problem in result.citation_problems),
        "",
        "Answer:",
        wrap(answer.text),
        "",
        f"Citations  : {', '.join(answer.citations) or 'none'}",
    ]
    if answer.evidence:
        lines.append("Evidence (sentence score):")
        lines += [f"   {e.score:.3f}  {e.chunk_id}" for e in answer.evidence]
    if result.retrieval.contexts:
        lines.append(
            "Contexts   : "
            + ", ".join(
                f"{c.parent.chunk_id} ({c.score:.3f})"
                for c in result.retrieval.contexts
            )
        )
    return "\n".join(lines)


def mark(result: CaseRetrieval) -> str:
    verdict = "OK" if result.decision_correct else "WRONG"
    return f"decision: {result.decision.value} {verdict}"


def render_retrieval_report(
    summary: IndexSummary,
    cases_path: Path,
    results: list[CaseRetrieval],
    min_score: float,
) -> str:
    supported = [r for r in results if r.scores]
    abstain = [r for r in results if not r.scores]
    lines = [
        f"Retrieval evaluation on {cases_path.name}: {len(results)} cases "
        f"({len(supported)} supported, {len(abstain)} should abstain)",
        f"collection : {summary.collection} | model: {summary.model_id}",
        f"min score  : {min_score} (abstain below it)",
        "",
        "Supported cases (* = context from an expected document)",
    ]
    for result in supported:
        expected = set(result.case.expected_sources)
        ranks = [
            rank
            for rank, c in enumerate(result.contexts, start=1)
            if c.parent.document_id in expected
        ]
        coverage = " / ".join(f"{s.term_coverage:.2f}" for s in result.scores.values())
        lines += [
            f"{result.case.id}  first relevant rank: {ranks[0] if ranks else '-'}"
            f" | top score: {result.top_score:.3f}"
            f" | term coverage @{'/@'.join(map(str, result.scores))}: {coverage}"
            f" | {mark(result)}",
            "       "
            + ", ".join(
                c.parent.chunk_id + ("*" if c.parent.document_id in expected else "")
                for c in result.contexts
            ),
            *("       " + line for line in render_safety(result.safety_events)),
        ]
    lines += ["", "Should-abstain cases (top score feeds the abstention rule)"]
    for result in abstain:
        top = f"{result.top_score:.3f}" if result.top_score is not None else "-"
        lines.append(
            f"{result.case.id}  top score: {top} | {mark(result)} | "
            + ", ".join(c.parent.chunk_id for c in result.contexts[:3])
        )
        lines += ["       " + line for line in render_safety(result.safety_events)]
    lines += [
        "",
        f"Averages over {len(supported)} supported cases",
        "  k   recall  precision  MRR    term coverage",
    ]
    for k, s in averages(results).items():
        lines.append(
            f"  {k:<3} {s.recall:<7.2f} {s.precision:<10.2f} "
            f"{s.reciprocal_rank:<6.2f} {s.term_coverage:.2f}"
        )
    correct = sum(r.decision_correct for r in results)
    lines += [
        "",
        f"Decision accuracy: {correct}/{len(results)} = {correct / len(results):.2f}",
    ]
    return "\n".join(lines)


@click.group()
def main() -> None:
    """Northstar support RAG pipeline."""


@main.command()
@model_option
@strategy_option
@source_option
def index(model: str, strategy: str, source: Path) -> None:
    """Rebuild the index from the source documents and print a summary."""

    with built_index(model, strategy, source) as (_, _, built, load_s, build_s):
        click.echo(render_summary(built.summary, load_s, build_s))


@main.command()
@click.argument("question")
@model_option
@strategy_option
@k_option
@min_score_option
@source_option
def search(
    question: str, model: str, strategy: str, k: int, min_score: float, source: Path
) -> None:
    """Show the k contexts retrieved for a question (no answer generated)."""

    if not question.strip():
        raise click.BadParameter("the question is empty.", param_hint="QUESTION")
    with built_index(model, strategy, source) as (store, embedder, built, _, _):
        result = Retriever(store, embedder, built).retrieve(question, k)
        click.echo(render_contexts(built.summary, question, k, result, min_score))


@main.command("eval-retrieval")
@model_option
@strategy_option
@min_score_option
@cases_option
@source_option
def eval_retrieval(
    model: str, strategy: str, min_score: float, cases: Path, source: Path
) -> None:
    """Retrieval metrics at k = 1, 3, 5 on labelled cases (ADR 0013)."""

    loaded = load_cases(cases)
    with built_index(model, strategy, source) as (store, embedder, built, _, _):
        retriever = Retriever(store, embedder, built)
        results = [
            evaluate_retrieval_case(retriever, case, min_score=min_score)
            for case in loaded
        ]
    click.echo(render_retrieval_report(built.summary, cases, results, min_score))


@main.command()
@click.argument("question")
@model_option
@strategy_option
@k_option
@min_score_option
@source_option
def ask(
    question: str, model: str, strategy: str, k: int, min_score: float, source: Path
) -> None:
    """Answer a question with citations (extractive generator, no API key)."""

    if not question.strip():
        raise click.BadParameter("the question is empty.", param_hint="QUESTION")
    with built_index(model, strategy, source) as (store, embedder, built, _, _):
        generator = ExtractiveGenerator(embedder)
        pipeline = RagPipeline(
            Retriever(store, embedder, built), generator, k=k, min_score=min_score
        )
        result = pipeline.answer(question)
    click.echo(render_answer(built.summary, result, min_score, generator.name))


def render_run_summary(run: str, selected: bool, summary: RunSummary) -> str:
    role = "selected" if selected else "baseline"
    return "\n".join(
        [
            f"Run {run} ({role}) on {summary.cases} cases",
            f"  decision accuracy : {fmt(summary.decision_accuracy)}",
            f"  recall / MRR      : {fmt(summary.recall)} / {fmt(summary.mrr)}",
            f"  term coverage     : {fmt(summary.term_coverage)}",
            f"  answer relevance  : {fmt(summary.answer_relevance)}",
            f"  faithfulness      : {fmt(summary.faithfulness)}",
            f"  citation validity : {fmt(summary.citation_validity)}",
            "  statuses          : "
            + ", ".join(f"{k}={v}" for k, v in summary.statuses.items()),
        ]
    )


@main.command()
@click.option(
    "--run",
    "run_name",
    default=None,
    help="Run name from the frozen config (default: the selected run).",
)
@cases_option
@click.option(
    "--config",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=DEFAULT_CONFIG,
    show_default=True,
    help="Frozen configuration (ADR 0021).",
)
@click.option(
    "--output-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path("reports/results"),
    show_default=True,
)
@source_option
def evaluate(
    run_name: str | None, cases: Path, config: Path, output_dir: Path, source: Path
) -> None:
    """Evaluate a frozen run end to end; write Markdown and JSON results."""

    frozen, config_sha256 = load_frozen(config)
    try:
        run, settings = frozen.run(run_name)
    except ValueError as error:
        raise click.BadParameter(str(error), param_hint="--run") from None
    loaded = load_cases(cases)
    model, strategy = settings.embedding_model, settings.strategy.value
    with built_index(model, strategy, source) as (store, embedder, built, _, _):
        generator = ExtractiveGenerator(
            embedder, max_sentences=frozen.generation.max_sentences
        )
        pipeline = RagPipeline(
            Retriever(store, embedder, built),
            generator,
            k=settings.k,
            min_score=settings.min_score,
        )
        results = [evaluate_case(pipeline, case, settings.k) for case in loaded]
    summary = summarise(results)
    selected = run == frozen.selected
    markdown = render_markdown(
        run,
        selected,
        settings,
        frozen.generation,
        built.summary.model_id,
        cases,
        config_sha256,
        results,
        summary,
    )
    trace = {
        "run": run,
        "selected": selected,
        "config_sha256": config_sha256,
        "settings": settings.model_dump(mode="json"),
        "generation": frozen.generation.model_dump(mode="json"),
        "model_id": built.summary.model_id,
        "collection": built.summary.collection,
        "cases_file": cases.as_posix(),
        "summary": summary.model_dump(mode="json"),
        "results": [result.model_dump(mode="json") for result in results],
    }
    md_path, json_path = write_outputs(output_dir, run, cases, markdown, trace)
    click.echo(render_run_summary(run, selected, summary))
    wrong = [r.case.id for r in results if not r.decision_correct]
    click.echo(f"  wrong decisions   : {', '.join(wrong) or 'none'}")
    click.echo(f"Wrote {md_path.as_posix()} and {json_path.as_posix()}")
