"""Unit tests for deterministic answer grounding."""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import service
from app.assistant.deps import DocumentAgentDeps
from app.assistant.outputs import (
    AnswerVerification,
    Citation,
    GroundedAnswer,
)
from app.grounding.validator import (
    CONFLICTING_EVIDENCE_ANSWER,
    INSUFFICIENT_EVIDENCE_ANSWER,
    validate_grounded_answer,
)
from retrieval_engine.models import RetrievalPassage


def make_passage() -> RetrievalPassage:
    """Create one retrieved passage for grounding tests."""
    return RetrievalPassage(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        accession_number="test-accession",
        ticker="AAPL",
        fiscal_year=2023,
        filing_type="10-K",
        company_name="Apple Inc.",
        source_url="https://www.sec.gov/Archives/edgar/data/320193/test.htm",
        chunk_text="Net sales increased by 8 percent during the fiscal year.",
        token_count=11,
    )


def test_valid_citation_attaches_retrieved_passage() -> None:
    """A valid exact quote is attached from retrieval, not model output."""
    passage = make_passage()
    answer = GroundedAnswer(
        answer="Net sales increased [1].",
        evidence_status="sufficient",
        citations=[
            Citation(
                marker="[1]",
                chunk_id=passage.chunk_id,
                quote="Net sales increased by 8 percent",
            )
        ],
    )

    validated = validate_grounded_answer(answer, {passage.chunk_id: passage})

    assert validated.cited_passages[0].chunk_id == passage.chunk_id
    assert validated.cited_passages[0].chunk_text == passage.chunk_text
    assert validated.cited_passages[0].source_url == passage.source_url


def test_fabricated_or_inexact_citation_returns_refusal() -> None:
    """A missing chunk or quote that is not verbatim cannot pass validation."""
    passage = make_passage()
    answer = GroundedAnswer(
        answer="Revenue grew [1].",
        evidence_status="sufficient",
        citations=[
            Citation(
                marker="[1]",
                chunk_id=passage.chunk_id,
                quote="Revenue increased",
            )
        ],
    )

    validated = validate_grounded_answer(answer, {passage.chunk_id: passage})

    assert validated.answer == INSUFFICIENT_EVIDENCE_ANSWER
    assert validated.citations == []


def test_insufficient_or_conflicting_evidence_returns_fixed_refusal() -> None:
    """Evidence status deterministically selects a controlled refusal."""
    insufficient = GroundedAnswer(
        answer="Possibly yes.",
        evidence_status="insufficient",
        citations=[],
    )
    conflicting = GroundedAnswer(
        answer="The answer is yes.",
        evidence_status="conflicting",
        citations=[],
    )

    assert (
        validate_grounded_answer(insufficient, {}).answer
        == INSUFFICIENT_EVIDENCE_ANSWER
    )
    assert (
        validate_grounded_answer(conflicting, {}).answer == CONFLICTING_EVIDENCE_ANSWER
    )


@pytest.mark.asyncio
async def test_answer_question_refuses_when_agent_returns_no_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Answers without citations are refused before verifier invocation."""
    model_answer = GroundedAnswer(
        answer="This is an unsupported answer.",
        evidence_status="sufficient",
        citations=[],
    )
    run = AsyncMock(return_value=SimpleNamespace(output=model_answer))
    monkeypatch.setattr(service.research_agent, "run", run)
    verify = AsyncMock()
    monkeypatch.setattr(service, "verify_answer", verify)

    answer = await service.answer_question(session=AsyncSession(), question="Question?")

    assert answer.answer == INSUFFICIENT_EVIDENCE_ANSWER
    assert answer.citations == []
    verify.assert_not_awaited()


@pytest.mark.asyncio
async def test_answer_question_returns_answer_only_after_verifier_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The final result retains citations only after the verifier approves."""
    passage = make_passage()
    model_answer = GroundedAnswer(
        answer="Net sales increased [1].",
        evidence_status="sufficient",
        citations=[
            Citation(
                marker="[1]",
                chunk_id=passage.chunk_id,
                quote="Net sales increased by 8 percent",
            )
        ],
    )

    async def run_agent(
        question: str,
        *,
        deps: DocumentAgentDeps,
        timeout: float,
    ) -> SimpleNamespace:
        deps.retrieved_passages[passage.chunk_id] = passage
        return SimpleNamespace(output=model_answer)

    monkeypatch.setattr(service.research_agent, "run", run_agent)
    verify = AsyncMock(return_value=AnswerVerification(verdict="valid", issues=[]))
    monkeypatch.setattr(service, "verify_answer", verify)

    answer = await service.answer_question(session=AsyncSession(), question="Question?")

    assert answer.answer == model_answer.answer
    assert answer.cited_passages[0].chunk_id == passage.chunk_id
    verify.assert_awaited_once()


@pytest.mark.asyncio
async def test_answer_question_refuses_when_verifier_finds_contradiction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A verifier contradiction returns a fixed conflict refusal."""
    passage = make_passage()
    model_answer = GroundedAnswer(
        answer="Net sales increased [1].",
        evidence_status="sufficient",
        citations=[
            Citation(
                marker="[1]",
                chunk_id=passage.chunk_id,
                quote="Net sales increased by 8 percent",
            )
        ],
    )

    async def run_agent(
        question: str,
        *,
        deps: DocumentAgentDeps,
        timeout: float,
    ) -> SimpleNamespace:
        deps.retrieved_passages[passage.chunk_id] = passage
        return SimpleNamespace(output=model_answer)

    monkeypatch.setattr(service.research_agent, "run", run_agent)
    monkeypatch.setattr(
        service,
        "verify_answer",
        AsyncMock(
            return_value=AnswerVerification(
                verdict="contradicted",
                issues=[],
            )
        ),
    )

    answer = await service.answer_question(session=AsyncSession(), question="Question?")

    assert answer.answer == CONFLICTING_EVIDENCE_ANSWER
    assert answer.citations == []


@pytest.mark.asyncio
async def test_answer_question_refuses_when_verifier_times_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A verifier timeout does not allow the unchecked answer through."""
    passage = make_passage()
    model_answer = GroundedAnswer(
        answer="Net sales increased [1].",
        evidence_status="sufficient",
        citations=[
            Citation(
                marker="[1]",
                chunk_id=passage.chunk_id,
                quote="Net sales increased by 8 percent",
            )
        ],
    )

    async def run_agent(
        question: str,
        *,
        deps: DocumentAgentDeps,
        timeout: float,
    ) -> SimpleNamespace:
        deps.retrieved_passages[passage.chunk_id] = passage
        return SimpleNamespace(output=model_answer)

    monkeypatch.setattr(service.research_agent, "run", run_agent)
    verify = AsyncMock(side_effect=TimeoutError)
    monkeypatch.setattr(service, "verify_answer", verify)

    answer = await service.answer_question(session=AsyncSession(), question="Question?")

    assert answer.answer == INSUFFICIENT_EVIDENCE_ANSWER
    assert answer.citations == []
