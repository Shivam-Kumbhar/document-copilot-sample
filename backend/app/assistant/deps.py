"""Runtime dependencies available to the document research agent."""

from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.outputs import FilingExcerpt
from retrieval_engine.models import RetrievalPassage


@dataclass(slots=True)
class DocumentAgentDeps:
    """Request-scoped database access and evidence gathered by the agent."""

    session: AsyncSession
    search_completed: bool = False
    retrieved_passages: dict[int, RetrievalPassage] = field(default_factory=dict)

    def expose_passages(self, passages: list[RetrievalPassage]) -> list[FilingExcerpt]:
        """Assign stable citation numbers for the duration of the request."""
        numbers = {
            passage.chunk_id: number
            for number, passage in self.retrieved_passages.items()
        }
        excerpts = []
        for passage in passages:
            number = numbers.setdefault(
                passage.chunk_id, len(self.retrieved_passages) + 1
            )
            self.retrieved_passages[number] = passage
            excerpts.append(
                FilingExcerpt(
                    source=number,
                    ticker=passage.ticker,
                    fiscal_year=passage.fiscal_year,
                    filing_type=passage.filing_type,
                    text=passage.chunk_text,
                )
            )
        return excerpts
