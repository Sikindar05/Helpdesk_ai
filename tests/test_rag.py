"""Tests for RAG chunking, idempotent IDs, and real Qdrant vector retrieval."""

import pytest

from app.rag.ingestion import load_all_policy_chunks, make_point_id, split_with_overlap
from app.rag.retriever import RetrievalResult, format_context_for_prompt


def test_policy_chunking_preserves_sections_and_is_deterministic() -> None:
    chunks = load_all_policy_chunks()
    assert len(chunks) >= 20
    sources = {c.source for c in chunks}
    assert "Leave Policy" in sources
    assert "IT Support and Security Policy" in sources
    assert "Work From Home (Hybrid Work) Policy" in sources

    # Deterministic UUIDv5 ensures idempotent Qdrant upserts
    id1 = make_point_id("leave_policy.md", "Section 2: Annual Leave Entitlement", 0)
    id2 = make_point_id("leave_policy.md", "Section 2: Annual Leave Entitlement", 0)
    id3 = make_point_id("leave_policy.md", "Section 3: Leave Carryover and Payout Rules", 0)
    assert id1 == id2
    assert id1 != id3


def test_word_overlap_windowing() -> None:
    words = " ".join(f"w{i}" for i in range(100))
    pieces = split_with_overlap(words, chunk_size=40, overlap=10)
    assert len(pieces) == 3
    # Last 10 words of chunk 0 should repeat at start of chunk 1
    assert pieces[0].split()[-10:] == pieces[1].split()[:10]


def test_insufficient_context_formatting() -> None:
    empty = RetrievalResult(query="company yacht policy")
    formatted = format_context_for_prompt(empty)
    assert "NO_RELEVANT_POLICY_FOUND" in formatted


def test_real_embeddings_and_qdrant_in_memory_retrieval() -> None:
    pytest.importorskip("sentence_transformers")
    pytest.importorskip("qdrant_client")
    from qdrant_client import QdrantClient

    from app.rag.ingestion import ingest_policies
    from app.rag.retriever import PolicyRetriever

    client = QdrantClient(":memory:")
    try:
        count_first = ingest_policies(client=client)
        count_second = ingest_policies(client=client)
        assert count_first > 0
        # Re-ingesting must not duplicate points
        retriever = PolicyRetriever(client=client)
        assert retriever.count_points() == count_first == count_second

        leave_res = retriever.retrieve("What is the company's leave policy?")
        assert leave_res.has_sufficient_context is True
        assert any("Leave Policy" in src for src in leave_res.sources)

        pwd_res = retriever.retrieve("How do I reset my password?")
        assert pwd_res.has_sufficient_context is True
        assert any("IT Support and Security Policy" in src for src in pwd_res.sources)

        unanswerable = retriever.retrieve(
            "What is the company yacht rental reimbursement policy?",
            score_threshold=0.50,
        )
        assert unanswerable.has_sufficient_context is False
    finally:
        client.close()
