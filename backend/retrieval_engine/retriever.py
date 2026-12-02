"""Orchestrator for parallel hybrid retrieval and neighbor expansion."""

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from retrieval_engine.embeddings import get_embedding
from retrieval_engine.fusion import rrf_fuse
from retrieval_engine.keyword import keyword_search
from retrieval_engine.models import FilterParams, RetrievalResult
from retrieval_engine.neighbors import expand_neighbors
from retrieval_engine.vector import vector_search


async def retrieve(
    session: AsyncSession,
    query: str,
    filters: FilterParams | None = None,
    vector_k: int = 50,
    keyword_k: int = 50,
    rrf_k: int = 60,
    rrf_top_k: int = 20,
    neighbor_window: int = 1,
) -> RetrievalResult:
    """Embed a query, run vector and keyword search in parallel, and expand context."""
    active_filters = filters if filters is not None else FilterParams()
    query_embedding = await get_embedding(query)
    bind = session.bind
    if bind is None:
        raise RuntimeError("Retrieval requires a bound database session.")
    session_factory = async_sessionmaker(bind=bind, expire_on_commit=False)
    async with (
        session_factory() as vector_session,
        session_factory() as keyword_session,
    ):
        vector_results, keyword_results = await asyncio.gather(
            vector_search(vector_session, query_embedding, active_filters, vector_k),
            keyword_search(keyword_session, query, active_filters, keyword_k),
        )
    fused = rrf_fuse(
        vector_results,
        keyword_results,
        k=rrf_k,
        top_k=rrf_top_k,
    )
    expanded = await expand_neighbors(session, fused, neighbor_window)
    return RetrievalResult(
        query=query,
        filters=active_filters,
        passages=expanded,
        total_vector_candidates=len(vector_results),
        total_keyword_candidates=len(keyword_results),
        fused_count=len(fused),
        expanded_count=len(expanded),
    )
