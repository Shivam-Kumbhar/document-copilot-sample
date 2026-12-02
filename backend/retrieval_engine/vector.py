"""Vector similarity search over pgvector embeddings."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.document_chunk import DocumentChunk
from app.database.source_document import SourceDocument
from retrieval_engine.filters import apply_filters
from retrieval_engine.models import FilterParams, RetrievalPassage


async def vector_search(
    session: AsyncSession,
    query_embedding: list[float],
    filters: FilterParams,
    k: int = 50,
) -> list[RetrievalPassage]:
    """Return the nearest passages by cosine similarity."""
    distance = DocumentChunk.embedding.cosine_distance(query_embedding)
    stmt = (
        select(
            DocumentChunk,
            SourceDocument,
            distance.label("cosine_distance"),
        )
        .join(SourceDocument, DocumentChunk.document_id == SourceDocument.id)
        .where(DocumentChunk.embedding.is_not(None))
    )
    stmt = apply_filters(stmt, filters, SourceDocument.__table__)
    stmt = stmt.order_by(distance).limit(k)

    result = await session.execute(stmt)
    passages: list[RetrievalPassage] = []
    for chunk, document, cosine_distance in result.all():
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
                vector_score=max(0.0, min(1.0, 1.0 - float(cosine_distance))),
            )
        )
    return passages
