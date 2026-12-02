"""Unit tests for SQLAlchemy metadata filter building."""

from sqlalchemy import column, select, table

from retrieval_engine.filters import apply_filters
from retrieval_engine.models import FilterParams


def test_apply_filters_all() -> None:
    """All configured filters are included in the SQL statement."""
    source_doc = table(
        "source_documents",
        column("ticker"),
        column("fiscal_year"),
        column("filing_type"),
    )
    stmt = apply_filters(
        select(source_doc),
        FilterParams(ticker="AAPL", fiscal_year=2023, filing_type="10-K"),
        source_doc,
    )

    compiled = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "ticker = 'AAPL'" in compiled
    assert "fiscal_year = 2023" in compiled
    assert "filing_type = '10-K'" in compiled


def test_apply_filters_empty() -> None:
    """No filter clause is added for an empty filter model."""
    source_doc = table("source_documents", column("ticker"))
    stmt = apply_filters(select(source_doc), FilterParams(), source_doc)

    compiled = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "WHERE" not in compiled.upper()
