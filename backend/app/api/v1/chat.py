"""Streaming chat endpoint."""

import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic_ai.exceptions import (
    ModelAPIError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from app.auth.dependencies import CurrentUser
from app.chat.schemas import ChatRequest
from app.chat.service import find_owned_thread, generate_and_persist_turn
from app.database.session import get_db

router = APIRouter(prefix="/chat", tags=["chat"])
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


def _event(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _token_chunks(text: str, size: int = 24) -> list[str]:
    """Split completed text into bounded SSE token-delta chunks."""
    return [text[index : index + size] for index in range(0, len(text), size)]


@router.post("/stream")
async def stream_chat(
    request: ChatRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> StreamingResponse:
    """Generate a verified grounded answer, persist it, then stream it."""
    thread = await find_owned_thread(
        session,
        uuid.UUID(str(current_user.id)),
        request.thread_id,
    )
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thread not found.",
        )

    try:
        answer, message_id = await generate_and_persist_turn(
            session,
            thread,
            request.message,
        )
    except (
        ModelAPIError,
        UnexpectedModelBehavior,
        UsageLimitExceeded,
        TimeoutError,
    ) as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The research model could not generate a response.",
        ) from exc

    async def events() -> AsyncIterator[str]:
        for chunk in _token_chunks(answer.answer):
            yield _event("token", {"text": chunk})
        for citation in answer.citations:
            yield _event(
                "citation",
                citation.model_dump(mode="json"),
            )
        yield _event(
            "sources",
            {
                "passages": [
                    passage.model_dump(mode="json") for passage in answer.cited_passages
                ]
            },
        )
        yield _event(
            "done",
            {
                "thread_id": str(request.thread_id),
                "message_id": str(message_id),
                "evidence_status": answer.evidence_status,
            },
        )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
