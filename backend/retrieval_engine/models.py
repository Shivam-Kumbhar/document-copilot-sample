"""Pydantic contracts for hybrid retrieval."""

import uuid

from pydantic import BaseModel, Field


class FilterParams(BaseModel):
    """Optional metadata filters for retrieval."""

    ticker: str | None = Field(
        default=None, description="Stock ticker, for example 'AAPL'."
    )
    fiscal_year: int | None = Field(
        default=None,
        ge=2000,
        le=2100,
        description="Fiscal year, for example 2023.",
    )
    filing_type: str | None = Field(
        default=None, description="Filing type such as '10-K' or '10-Q'."
    )
    latest: bool = Field(
        default=False, description="Limit results to the latest available fiscal year."
    )

    def is_empty(self) -> bool:
        """Return whether no metadata filter is set."""
        return not self.model_dump(exclude_defaults=True)


class RetrievalPassage(BaseModel):
    """A retrieved passage with citation metadata and ranking scores."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    accession_number: str
    ticker: str
    fiscal_year: int
    filing_type: str
    company_name: str
    source_url: str
    section: str | None = None
    page_number: int | None = None
    source_start: int | None = None
    source_end: int | None = None
    chunk_text: str
    token_count: int
    vector_score: float | None = None
    keyword_score: float | None = None
    rrf_score: float | None = None
    neighbor_expanded: bool = False


class RetrievalResult(BaseModel):
    """Complete retrieval response and debugging statistics."""

    query: str
    filters: FilterParams
    passages: list[RetrievalPassage]
    total_vector_candidates: int
    total_keyword_candidates: int
    fused_count: int
    expanded_count: int
