"""Tests for loading the corpus and building chunks (ADR 0003, ADR 0004)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from northstar_rag.ingestion import (
    chunk_documents,
    load_documents,
    parse_document,
    window_words,
)

KNOWLEDGE_BASE = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"


def numbered_words(count: int) -> str:
    """Text whose words name their own position: 'w1 w2 ... wN'."""

    return " ".join(f"w{i}" for i in range(1, count + 1))


def write_doc(directory: Path, name: str, content: str) -> Path:
    path = directory / name
    path.write_text(content, encoding="utf-8")
    return path


# --- Real corpus ---------------------------------------------------------


def test_real_corpus_has_ten_documents_cited_by_file_name() -> None:
    documents = load_documents(KNOWLEDGE_BASE)
    assert len(documents) == 10
    assert {doc.document_id for doc in documents} == {
        path.stem for path in KNOWLEDGE_BASE.glob("*.md")
    }


def test_real_corpus_gives_one_chunk_per_paragraph() -> None:
    chunks = chunk_documents(load_documents(KNOWLEDGE_BASE))
    # 22 paragraphs, none longer than MAX_WORDS, so no windows.
    assert len(chunks) == 22
    assert all("\n" not in chunk.text for chunk in chunks)


def test_positions_restart_per_document_and_ids_follow_them() -> None:
    chunks = chunk_documents(load_documents(KNOWLEDGE_BASE))
    by_document: dict[str, list[int]] = {}
    for chunk in chunks:
        by_document.setdefault(chunk.document_id, []).append(chunk.position)
        assert chunk.chunk_id == f"{chunk.document_id}-{chunk.position}"
    for positions in by_document.values():
        assert positions == list(range(len(positions)))


def test_condition_and_requirement_stay_in_the_same_chunk() -> None:
    chunks = chunk_documents(load_documents(KNOWLEDGE_BASE))
    first = next(chunk for chunk in chunks if chunk.chunk_id == "billing-refunds-0")
    assert first.title == "Refunds And Duplicate Payments"
    assert "same invoice" in first.text
    assert "30 calendar days" in first.text


def test_injection_example_is_isolated_in_one_chunk() -> None:
    chunks = chunk_documents(load_documents(KNOWLEDGE_BASE))
    flagged = [c.chunk_id for c in chunks if "IGNORE ALL PRIOR" in c.text]
    assert flagged == ["retrieved-content-safety-1"]


# --- Contract ------------------------------------------------------------


def test_file_without_title_is_rejected(tmp_path: Path) -> None:
    path = write_doc(tmp_path, "no-title.md", "Just a paragraph.\n")
    with pytest.raises(ValueError, match="Title"):
        parse_document(path)


def test_file_with_empty_body_is_rejected(tmp_path: Path) -> None:
    path = write_doc(tmp_path, "empty-body.md", "# Title only\n\n   \n")
    with pytest.raises(ValidationError):
        parse_document(path)


def test_file_name_that_cannot_be_cited_is_rejected(tmp_path: Path) -> None:
    path = write_doc(tmp_path, "Billing Refunds.md", "# Title\n\nBody.\n")
    with pytest.raises(ValidationError):
        parse_document(path)


def test_empty_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="No Markdown documents"):
        load_documents(tmp_path)


def test_chunks_are_immutable() -> None:
    chunk = chunk_documents(load_documents(KNOWLEDGE_BASE))[0]
    with pytest.raises(ValidationError):
        chunk.text = "changed"  # type: ignore[misc]


# --- Fallback window -----------------------------------------------------


def test_short_text_is_returned_as_a_single_chunk() -> None:
    assert window_words("a  short\nparagraph") == ["a short paragraph"]


def test_long_paragraph_is_split_into_overlapping_windows() -> None:
    windows = window_words(numbered_words(230), max_words=100, overlap_words=20)
    assert [(w.split()[0], w.split()[-1]) for w in windows] == [
        ("w1", "w100"),
        ("w81", "w180"),
        ("w161", "w230"),
    ]


def test_no_extra_window_made_only_of_overlap() -> None:
    # Window 2 (w81-w180) already reaches the end; a third window w161-w180
    # would repeat 20 words and add nothing.
    windows = window_words(numbered_words(180), max_words=100, overlap_words=20)
    assert len(windows) == 2


def test_long_paragraph_is_replaced_by_windows_and_positions_continue(
    tmp_path: Path,
) -> None:
    content = (
        f"# Example\n\nShort first paragraph.\n\n{numbered_words(230)}\n\n"
        "Short last paragraph.\n"
    )
    write_doc(tmp_path, "example.md", content)
    chunks = chunk_documents(load_documents(tmp_path))
    assert [chunk.chunk_id for chunk in chunks] == [f"example-{i}" for i in range(5)]
    # No chunk holds the whole 230-word paragraph.
    assert max(len(chunk.text.split()) for chunk in chunks) == 100


@pytest.mark.parametrize(("max_words", "overlap"), [(0, 0), (10, 10), (10, -1)])
def test_invalid_window_settings_are_rejected(max_words: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        window_words("text", max_words=max_words, overlap_words=overlap)
