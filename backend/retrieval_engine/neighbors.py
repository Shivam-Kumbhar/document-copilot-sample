"""Neighbor chunk expansion for retrieval context continuity."""

import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.document_chunk import DocumentChunk
from retrieval_engine.models import RetrievalPassage
from retrieval_engine.passages import select_passages


async def expand_neighbors(
    session: AsyncSession,
    seed_passages: list[RetrievalPassage],
    window: int = 1,
) -> list[RetrievalPassage]:
    """Fetch adjacent chunks within each source document and preserve seed rank."""
    if not seed_passages or window < 1:
        return list(seed_passages)

    seed_ids = [passage.chunk_id for passage in seed_passages]
    seed_location_result = await session.execute(
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            DocumentChunk.chunk_index,
        ).where(DocumentChunk.id.in_(seed_ids))
    )
    seed_locations = {
        str(chunk_id): (document_id, chunk_index)
        for chunk_id, document_id, chunk_index in seed_location_result.all()
    }

    seed_keys = {
        location
        for passage in seed_passages
        if (location := seed_locations.get(str(passage.chunk_id))) is not None
    }
    neighbor_pairs: list[tuple[uuid.UUID, int]] = []
    for document_id, chunk_index in seed_keys:
        for offset in range(-window, window + 1):
            neighbor_index = chunk_index + offset
            if neighbor_index >= 0:
                pair = (document_id, neighbor_index)
                if pair not in seed_keys:
                    neighbor_pairs.append(pair)

    neighbor_pairs = list(dict.fromkeys(neighbor_pairs))
    if not neighbor_pairs:
        return list(seed_passages)

    conditions = [
        and_(
            DocumentChunk.document_id == document_id,
            DocumentChunk.chunk_index == chunk_index,
        )
        for document_id, chunk_index in neighbor_pairs
    ]
    stmt = (
        select_passages()
        .where(or_(*conditions))
        .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
    )
    result = await session.execute(stmt)

    neighbors: dict[tuple[uuid.UUID, int], RetrievalPassage] = {}
    for chunk, document in result.all():
        neighbors[chunk.document_id, chunk.chunk_index] = RetrievalPassage(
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
            neighbor_expanded=True,
        )
    expanded: list[RetrievalPassage] = []
    for passage in seed_passages:
        expanded.append(passage)
        location = seed_locations.get(str(passage.chunk_id))
        if location is None:
            continue
        document_id, chunk_index = location
        for index in range(chunk_index - window, chunk_index + window + 1):
            neighbor = neighbors.pop((document_id, index), None)
            if neighbor is not None:
                expanded.append(neighbor)
    return expanded
