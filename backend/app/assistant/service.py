"""Application service for grounded filing research."""

import structlog
from pydantic_ai.exceptions import (
    ModelAPIError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.agent import research_agent
from app.assistant.deps import DocumentAgentDeps
from app.assistant.outputs import GroundedAnswer
from app.assistant.verifier import verify_answer
from app.grounding.validator import refuse_answer, validate_grounded_answer

logger = structlog.get_logger(__name__)


async def answer_question(
    session: AsyncSession,
    question: str,
) -> GroundedAnswer:
    """Run the filing agent and validate its citations before returning output."""
    deps = DocumentAgentDeps(session=session)
    result = await research_agent.run(question, deps=deps, timeout=60)
    grounded_answer = validate_grounded_answer(
        result.output,
        deps.retrieved_passages,
    )
    if grounded_answer.evidence_status != "sufficient":
        return grounded_answer

    try:
        verification = await verify_answer(question, grounded_answer)
    except (ModelAPIError, UnexpectedModelBehavior, UsageLimitExceeded, TimeoutError):
        logger.exception("answer_verification_failed")
        return refuse_answer()

    if verification.verdict == "valid" and not verification.issues:
        return grounded_answer
    if verification.verdict == "contradicted":
        return refuse_answer("conflicting")
    return refuse_answer()
