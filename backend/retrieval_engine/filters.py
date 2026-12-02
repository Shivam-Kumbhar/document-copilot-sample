"""SQLAlchemy metadata filter clause builder."""

from typing import Any

from sqlalchemy.sql import Select

from retrieval_engine.models import FilterParams


def apply_filters(
    stmt: Select[Any],
    filters: FilterParams,
    source_doc_table: Any,
) -> Select[Any]:
    """Apply configured source-document filters to a SQLAlchemy statement."""
    if filters.ticker is not None:
        stmt = stmt.where(source_doc_table.c.ticker == filters.ticker)
    if filters.fiscal_year is not None:
        stmt = stmt.where(source_doc_table.c.fiscal_year == filters.fiscal_year)
    if filters.filing_type is not None:
        stmt = stmt.where(source_doc_table.c.filing_type == filters.filing_type)
    return stmt
