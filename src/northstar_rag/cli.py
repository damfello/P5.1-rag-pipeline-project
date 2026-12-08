"""Command line: `uv run northstar-rag --help` (ADR 0011)."""

import json
import time
from pathlib import Path

import click

from .embeddings import SPECS, Embedder, SentenceTransformerEmbedder, get_spec
from .indexing import IndexSummary, Strategy, build_index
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


def make_embedder(model_key: str) -> Embedder:
    """Load the real model. Tests replace this function to avoid downloads."""

    return SentenceTransformerEmbedder(get_spec(model_key))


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


@click.group()
def main() -> None:
    """Northstar support RAG pipeline."""


@main.command()
@model_option
@strategy_option
@source_option
def index(model: str, strategy: str, source: Path) -> None:
    """Rebuild the index from the source documents and print a summary."""

    started = time.perf_counter()
    embedder = make_embedder(model)
    loaded = time.perf_counter()
    store = VectorStore()
    try:
        summary = build_index(store, embedder, Strategy(strategy), source, model)
    finally:
        store.close()
    built = time.perf_counter()
    click.echo(render_summary(summary, loaded - started, built - loaded))
