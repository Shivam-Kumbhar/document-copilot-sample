"""Streaming chat endpoint."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic_ai.exceptions import (
    ModelAPIError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from sqlalchemy.exc import SQLAlchemyError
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


@router.post("/stream")
async def stream_chat(
    request: ChatRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
    http_request: Request,
) -> StreamingResponse:
    """Send a completed, verified answer as SSE after atomic persistence."""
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
            http_request.is_disconnected,
        )
    except asyncio.CancelledError:
        await session.rollback()
        raise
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
    except (SQLAlchemyError, OSError) as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The database is unavailable.",
        ) from exc

    async def events() -> AsyncIterator[str]:
        yield _event("answer", {"text": answer.answer})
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
