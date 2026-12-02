"""Unit tests for reciprocal rank fusion."""

import uuid

from retrieval_engine.fusion import rrf_fuse
from retrieval_engine.models import RetrievalPassage


def make_passage(chunk_id: uuid.UUID) -> RetrievalPassage:
    """Create a minimal retrieval passage for ranking tests."""
    return RetrievalPassage(
        chunk_id=chunk_id,
        document_id=uuid.uuid4(),
        accession_number="test",
        ticker="AAPL",
        fiscal_year=2023,
        filing_type="10-K",
        company_name="Apple",
        source_url="https://www.sec.gov/",
        chunk_text="test",
        token_count=10,
    )


def test_rrf_basic() -> None:
    """A passage in both lists gets a combined rank score."""
    first = uuid.UUID("11111111-1111-1111-1111-111111111111")
    second = uuid.UUID("22222222-2222-2222-2222-222222222222")
    third = uuid.UUID("33333333-3333-3333-3333-333333333333")

    vector_results = [make_passage(first), make_passage(second)]
    keyword_results = [make_passage(first), make_passage(third)]

    fused = rrf_fuse(vector_results, keyword_results, top_k=3)

    assert len(fused) == 3
    assert fused[0].chunk_id == first
    assert fused[0].rrf_score is not None
    assert fused[1].rrf_score is not None
    assert fused[0].rrf_score > fused[1].rrf_score


def test_rrf_deduplication() -> None:
    """A duplicate in one list uses its best rank."""
    first = uuid.UUID("11111111-1111-1111-1111-111111111111")
    vector_results = [make_passage(first), make_passage(first)]

    fused = rrf_fuse(vector_results, [], top_k=2)

    assert len(fused) == 1


def test_rrf_empty_lists() -> None:
    """Empty input produces an empty result."""
    assert rrf_fuse([], [], top_k=5) == []


def test_rrf_k_parameter() -> None:
    """A larger RRF constant reduces the rank-score spread."""
    ids = [uuid.UUID(int=index + 1) for index in range(5)]
    vector_results = [make_passage(chunk_id) for chunk_id in ids]
    keyword_results = [make_passage(chunk_id) for chunk_id in ids]

    low = rrf_fuse(vector_results, keyword_results, k=1, top_k=5)
    high = rrf_fuse(vector_results, keyword_results, k=100, top_k=5)

    assert low[0].rrf_score is not None
    assert low[-1].rrf_score is not None
    assert high[0].rrf_score is not None
    assert high[-1].rrf_score is not None
    spread_low = low[0].rrf_score - low[-1].rrf_score
    spread_high = high[0].rrf_score - high[-1].rrf_score
    assert spread_low > spread_high
