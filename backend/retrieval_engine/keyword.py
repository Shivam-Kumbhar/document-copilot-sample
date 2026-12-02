"""PostgreSQL full-text keyword search."""

import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.document_chunk import DocumentChunk
from app.database.source_document import SourceDocument
from retrieval_engine.filters import apply_filters
from retrieval_engine.models import FilterParams, RetrievalPassage


def build_tsquery(query_text: str) -> str:
    """Convert user text into a safely quoted AND tsquery expression."""
    words = re.findall(r"[^\s:|&!()\x27]+", query_text)
    if not words:
        return ""
    return " & ".join(f"'{word.replace(chr(39), chr(39) * 2)}'" for word in words)


async def keyword_search(
    session: AsyncSession,
    query_text: str,
    filters: FilterParams,
    k: int = 50,
) -> list[RetrievalPassage]:
    """Return passages ranked by PostgreSQL text-density search."""
    tsquery_text = build_tsquery(query_text)
    if not tsquery_text:
        return []

    tsquery = func.to_tsquery("english", tsquery_text)
    rank = func.ts_rank_cd(DocumentChunk.search_vector, tsquery, 32)
    stmt = (
        select(DocumentChunk, SourceDocument, rank.label("keyword_score"))
        .join(SourceDocument, DocumentChunk.document_id == SourceDocument.id)
        .where(DocumentChunk.search_vector.op("@@")(tsquery))
    )
    stmt = apply_filters(stmt, filters, SourceDocument.__table__)
    stmt = stmt.order_by(rank.desc()).limit(k)

    result = await session.execute(stmt)
    passages: list[RetrievalPassage] = []
    for chunk, document, keyword_score in result.all():
        passages.append(
            RetrievalPassage(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                accession_number=document.accession_number,
                ticker=document.ticker,
                fiscal_year=document.fiscal_year,
                filing_type=document.filing_type,
                company_name=document.company_name,
                source_url=document.source_url,
                section=chunk.section,
                page_number=chunk.page_number,
                source_start=chunk.source_start,
                source_end=chunk.source_end,
                chunk_text=chunk.chunk_text,
                token_count=chunk.token_count,
                keyword_score=float(keyword_score),
            )
        )
    return passages
