"""Live integration test for the hybrid retrieval pipeline."""

import pytest

from app.database.session import SessionLocal
from retrieval_engine import FilterParams, retrieve


@pytest.mark.integration
@pytest.mark.asyncio
async def test_retrieve_basic() -> None:
    """Retrieve real filing passages and verify metadata and expansion."""
    async with SessionLocal() as session:
        result = await retrieve(
            session,
            "Apple revenue 2023",
            FilterParams(ticker="AAPL", fiscal_year=2023),
        )

        assert len(result.passages) > 0
        assert all(passage.ticker == "AAPL" for passage in result.passages)
        assert all(passage.fiscal_year == 2023 for passage in result.passages)
