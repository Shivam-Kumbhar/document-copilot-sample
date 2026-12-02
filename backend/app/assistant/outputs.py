"""Typed inputs and outputs for grounded research answers."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from retrieval_engine.models import RetrievalPassage


class Citation(BaseModel):
    """A verifiable citation marker referring to a retrieved chunk."""

    marker: str = Field(
        description="A numbered citation marker used in the answer, such as [1]."
    )
    chunk_id: uuid.UUID = Field(
        description="UUID of the retrieved chunk supporting this citation."
    )
    quote: str = Field(
        min_length=1,
        description="An exact, short quote copied from the cited passage.",
    )


class SourcePassage(BaseModel):
    """A retrieved filing passage exposed with citation metadata."""

    chunk_id: uuid.UUID = Field(description="Unique ID of this document chunk.")
    document_id: uuid.UUID = Field(description="Source filing document ID.")
    accession_number: str = Field(description="SEC filing accession number.")
    ticker: str = Field(description="Company ticker symbol.")
    fiscal_year: int = Field(description="Fiscal year of the filing.")
    filing_type: str = Field(description="SEC filing type, such as 10-K.")
    company_name: str = Field(description="Company name in the source filing.")
    source_url: str = Field(description="URL of the source SEC filing.")
    section: str | None = Field(description="Filing section containing the passage.")
    page_number: int | None = Field(description="Source page number, if available.")
    source_start: int | None = Field(description="Passage start offset in source text.")
    source_end: int | None = Field(description="Passage end offset in source text.")
    chunk_text: str = Field(description="Verbatim source passage text.")
    token_count: int = Field(description="Token count for the passage.")

    @classmethod
    def from_retrieval(cls, passage: RetrievalPassage) -> "SourcePassage":
        """Create citation metadata from a retrieved passage."""
        return cls(
            chunk_id=passage.chunk_id,
            document_id=passage.document_id,
            accession_number=passage.accession_number,
            ticker=passage.ticker,
            fiscal_year=passage.fiscal_year,
            filing_type=passage.filing_type,
            company_name=passage.company_name,
            source_url=passage.source_url,
            section=passage.section,
            page_number=passage.page_number,
            source_start=passage.source_start,
            source_end=passage.source_end,
            chunk_text=passage.chunk_text,
            token_count=passage.token_count,
        )


class DraftCitation(BaseModel):
    """Reference to a numbered passage returned by a filing tool."""

    source: int = Field(
        ge=1, description="The passage's source number. For marker [3], use 3."
    )
    quote: str = Field(
        min_length=1, description="A short verbatim quote from the passage."
    )


class FilingExcerpt(BaseModel):
    """Passage and citation number shown to the research model."""

    source: int
    ticker: str
    fiscal_year: int
    filing_type: str
    text: str


class DraftAnswer(BaseModel):
    """Research model output before citation validation."""

    answer: str = Field(description="Concise answer with source numbers in brackets.")
    evidence_status: Literal["sufficient", "insufficient", "conflicting"] = Field(
        description=(
            "Whether retrieved passages support the answer, are insufficient, "
            "or contain materially conflicting evidence."
        )
    )
    citations: list[DraftCitation]


class GroundedAnswer(BaseModel):
    """Answer with source passages attached by the application."""

    answer: str
    evidence_status: Literal["sufficient", "insufficient", "conflicting"]
    citations: list[Citation]
    cited_passages: list[SourcePassage] = Field(
        default_factory=list,
        description="Passages attached by the application after citation validation.",
    )


class VerificationIssue(BaseModel):
    """A claim that the verifier could not confirm against cited evidence."""

    claim: str = Field(description="The answer claim that failed verification.")
    reason: str = Field(description="Brief explanation grounded in the supplied text.")


class AnswerVerification(BaseModel):
    """Structured verdict from the independent answer verification pass."""

    verdict: Literal["valid", "unsupported", "contradicted", "uncertain"] = Field(
        description=(
            "Whether the answer is fully supported, unsupported, contradicted, "
            "or cannot be confidently assessed from the supplied passages."
        )
    )
    issues: list[VerificationIssue] = Field(
        description="Brief claim-level issues; empty when the answer is valid."
    )
