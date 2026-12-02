"""Deterministic citation checks for grounded assistant responses."""

import re
from collections.abc import Mapping

from app.assistant.outputs import Citation, DraftAnswer, GroundedAnswer, SourcePassage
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
    answer: DraftAnswer,
    retrieved_passages: Mapping[int, RetrievalPassage],
) -> GroundedAnswer:
    """Reject unsupported citations and attach source data from retrieval."""
    if answer.evidence_status != "sufficient" or not answer.citations:
        return refuse_answer(answer.evidence_status)

    answer_markers = set(re.findall(r"\[[0-9]+\]", answer.answer))
    citations: list[Citation] = []
    cited_passages: list[SourcePassage] = []
    markers: set[str] = set()
    for citation in answer.citations:
        passage = retrieved_passages.get(citation.source)
        marker = f"[{citation.source}]"
        if (
            passage is None
            or marker in markers
            or marker not in answer_markers
            or citation.quote not in passage.chunk_text
        ):
            return refuse_answer()
        markers.add(marker)
        citations.append(
            Citation(marker=marker, chunk_id=passage.chunk_id, quote=citation.quote)
        )
        cited_passages.append(SourcePassage.from_retrieval(passage))

    if answer_markers != markers:
        return refuse_answer()

    return GroundedAnswer(
        answer=answer.answer,
        evidence_status=answer.evidence_status,
        citations=citations,
        cited_passages=cited_passages,
    )
