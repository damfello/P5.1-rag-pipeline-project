"""Command line: `uv run northstar-rag --help` (ADR 0011)."""

import json
import textwrap
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import click

from .embeddings import SPECS, Embedder, SentenceTransformerEmbedder, get_spec
from .indexing import BuiltIndex, IndexSummary, Strategy, build_index
from .retrieval import CANDIDATE_FACTOR, DEFAULT_K, RetrievedContext, Retriever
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


def render_contexts(
    summary: IndexSummary, question: str, k: int, contexts: list[RetrievedContext]
) -> str:
    lines = [
        f"Question   : {question}",
        f"collection : {summary.collection} | model: {summary.model_id}",
        f"k={k} | candidates={k * CANDIDATE_FACTOR} | contexts returned: "
        f"{len(contexts)}",
    ]
    for context in contexts:
        lines += [
            "",
            f"{context.rank}. {context.parent.chunk_id}  score={context.score:.3f}"
            f"  (matched {context.matched_chunk_id})",
            f"   {context.parent.title}",
            textwrap.indent(textwrap.fill(context.parent.text, width=84), "   "),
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
@source_option
def search(question: str, model: str, strategy: str, k: int, source: Path) -> None:
    """Show the k contexts retrieved for a question (no answer generated)."""

    if not question.strip():
        raise click.BadParameter("the question is empty.", param_hint="QUESTION")
    with built_index(model, strategy, source) as (store, embedder, built, _, _):
        contexts = Retriever(store, embedder, built).retrieve(question, k)
        click.echo(render_contexts(built.summary, question, k, contexts))
