"""Test endpoint for the hybrid retrieval engine."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser
from app.database.session import get_db
from retrieval_engine import FilterParams, retrieve

router = APIRouter(prefix="/retrieval", tags=["retrieval"])
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


class SearchRequest(BaseModel):
    """Parameters accepted by the retrieval test endpoint."""

    query: str = Field(min_length=1, description="Natural-language search query.")
    ticker: str | None = None
    fiscal_year: int | None = Field(default=None, ge=2000, le=2100)
    filing_type: str | None = None
    vector_k: int = Field(default=50, ge=1, le=500)
    keyword_k: int = Field(default=50, ge=1, le=500)
    rrf_top_k: int = Field(default=20, ge=1, le=500)
    neighbor_window: int = Field(default=1, ge=0, le=10)


@router.post("/search")
async def search_filings(
    request: SearchRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> dict[str, object]:
    """Search filings through the hybrid retrieval engine."""
    filters = FilterParams(
        ticker=request.ticker,
        fiscal_year=request.fiscal_year,
        filing_type=request.filing_type,
    )
    result = await retrieve(
        session,
        request.query,
        filters,
        vector_k=request.vector_k,
        keyword_k=request.keyword_k,
        rrf_top_k=request.rrf_top_k,
        neighbor_window=request.neighbor_window,
    )
    return result.model_dump()
