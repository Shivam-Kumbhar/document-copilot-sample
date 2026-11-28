"""Stubbed streaming chat endpoint."""

import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from app.auth.dependencies import CurrentUser
from app.chat.schemas import ChatRequest
from app.chat.service import find_owned_thread, persist_stub_turn
from app.database.session import get_db

router = APIRouter(prefix="/chat", tags=["chat"])
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


def _event(event: str, data: dict[str, str]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/stream")
async def stream_chat(
    request: ChatRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> StreamingResponse:
    """Persist a stubbed turn, then stream its deterministic response."""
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

    assistant_content = await persist_stub_turn(session, thread, request.message)

    async def events() -> AsyncIterator[str]:
        yield _event("token", {"text": "Chat is ready. "})
        yield _event("token", {"text": assistant_content.split(". ", 1)[1]})
        yield _event("done", {"thread_id": str(request.thread_id)})

    return StreamingResponse(events(), media_type="text/event-stream")
