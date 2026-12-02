"""Deterministic citation checks for grounded assistant responses."""

import uuid
from collections.abc import Mapping

from app.assistant.outputs import GroundedAnswer, SourcePassage
from retrieval_engine.models import RetrievalPassage

INSUFFICIENT_EVIDENCE_ANSWER = (
    "I don't have enough reliable evidence in the available SEC filings to answer that."
)
CONFLICTING_EVIDENCE_ANSWER = (
    "The available SEC filings contain conflicting evidence, so I can't provide "
    "a reliable answer."
)


def refuse_answer(evidence_status: str = "insufficient") -> GroundedAnswer:
    """Return a deterministic refusal for missing or contradictory evidence."""
    is_conflicting = evidence_status == "conflicting"
    return GroundedAnswer(
        answer=(
            CONFLICTING_EVIDENCE_ANSWER
            if is_conflicting
            else INSUFFICIENT_EVIDENCE_ANSWER
        ),
        evidence_status="conflicting" if is_conflicting else "insufficient",
        citations=[],
        cited_passages=[],
    )


def validate_grounded_answer(
    answer: GroundedAnswer,
    retrieved_passages: Mapping[uuid.UUID, RetrievalPassage],
) -> GroundedAnswer:
    """Reject unsupported citations and attach source data from retrieval."""
    if answer.evidence_status != "sufficient" or not answer.citations:
        return refuse_answer(answer.evidence_status)

    cited_ids: list[uuid.UUID] = []
    seen_cited_ids: set[uuid.UUID] = set()
    markers: set[str] = set()
    for citation in answer.citations:
        passage = retrieved_passages.get(citation.chunk_id)
        if (
            passage is None
            or citation.marker in markers
            or citation.marker not in answer.answer
            or citation.quote not in passage.chunk_text
        ):
            return refuse_answer()
        markers.add(citation.marker)
        if citation.chunk_id not in seen_cited_ids:
            cited_ids.append(citation.chunk_id)
            seen_cited_ids.add(citation.chunk_id)

    cited_passages = [
        SourcePassage.from_retrieval(retrieved_passages[chunk_id])
        for chunk_id in cited_ids
    ]
    return answer.model_copy(update={"cited_passages": cited_passages})
