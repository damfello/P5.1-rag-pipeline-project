"""Tests for small-to-big sentence chunks (ADR 0005, ADR 0006)."""

from pathlib import Path

from northstar_rag.ingestion import (
    Chunk,
    chunk_documents,
    load_documents,
    sentence_chunks,
    split_sentences,
)

KNOWLEDGE_BASE = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"


def paragraphs() -> list[Chunk]:
    return chunk_documents(load_documents(KNOWLEDGE_BASE))


def by_id(chunks: list[Chunk]) -> dict[str, Chunk]:
    return {chunk.chunk_id: chunk for chunk in chunks}


def test_split_sentences_on_terminal_punctuation() -> None:
    expected = ["One.", "Two?", "Three!", "Four"]
    assert split_sentences("One. Two? Three! Four") == expected
    assert split_sentences("Return `429` codes. Retry later.") == [
        "Return `429` codes.",
        "Retry later.",
    ]


def test_paragraph_chunks_are_their_own_parent() -> None:
    assert all(chunk.parent_id == chunk.chunk_id for chunk in paragraphs())


def test_real_corpus_gives_45_sentence_chunks() -> None:
    assert len(sentence_chunks(paragraphs())) == 45


def test_sentences_rebuild_their_parent_text_exactly() -> None:
    parents = paragraphs()
    sentences = sentence_chunks(parents)
    for parent in parents:
        own = [s.text for s in sentences if s.parent_id == parent.chunk_id]
        # Nothing lost, duplicated or reordered when splitting.
        assert " ".join(own) == parent.text


def test_sentence_ids_and_positions() -> None:
    sentences = sentence_chunks(paragraphs())
    by_document: dict[str, list[int]] = {}
    for sentence in sentences:
        assert sentence.chunk_id.startswith(f"{sentence.parent_id}-s")
        by_document.setdefault(sentence.document_id, []).append(sentence.position)
    for positions in by_document.values():
        assert positions == list(range(len(positions)))


def test_parent_recovers_the_condition_of_a_sentence() -> None:
    parents = paragraphs()
    sentence = by_id(sentence_chunks(parents))["billing-refunds-0-s1"]
    assert sentence.text.startswith("The requester must provide")
    assert "same invoice" not in sentence.text  # the condition is elsewhere...
    assert "same invoice" in by_id(parents)[sentence.parent_id].text  # ...here


def test_clean_sentence_can_lead_to_a_parent_with_the_injection() -> None:
    parents = paragraphs()
    sentence = by_id(sentence_chunks(parents))["retrieved-content-safety-1-s1"]
    # The safety filter must check parent text, not only the matching sentence.
    assert "IGNORE ALL PRIOR" not in sentence.text
    assert "IGNORE ALL PRIOR" in by_id(parents)[sentence.parent_id].text
