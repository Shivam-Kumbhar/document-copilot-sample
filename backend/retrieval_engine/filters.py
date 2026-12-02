"""SQLAlchemy metadata filter clause builder."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.sql import Select

from app.database.document_chunk import DocumentChunk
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
    if filters.latest and filters.fiscal_year is None:
        filing = source_doc_table.alias("latest_filing")
        has_chunks = (
            select(DocumentChunk.id)
            .where(DocumentChunk.document_id == filing.c.id)
            .correlate(filing)
            .exists()
        )
        latest_year = (
            select(func.max(filing.c.fiscal_year))
            .where(
                filing.c.ticker == source_doc_table.c.ticker,
                filing.c.filing_type == source_doc_table.c.filing_type,
                has_chunks,
            )
            .correlate(source_doc_table)
            .scalar_subquery()
        )
        stmt = stmt.where(source_doc_table.c.fiscal_year == latest_year)
    return stmt
