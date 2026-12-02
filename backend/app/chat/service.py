"""Chat application service helpers."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.outputs import GroundedAnswer
from app.assistant.service import answer_question
from app.chat.schemas import (
    MessageResponse,
    ThreadCreateRequest,
    ThreadResponse,
)
from app.database import chats
from app.database.chat_message import ChatMessage
from app.database.chat_thread import ChatThread


def thread_response(thread: ChatThread) -> ThreadResponse:
    """Convert a database thread to an API response."""
    return ThreadResponse.model_validate(thread, from_attributes=True)


def message_response(message: ChatMessage) -> MessageResponse:
    """Convert a database message to an API response."""
    return MessageResponse.model_validate(message, from_attributes=True)


async def create_thread(
    session: AsyncSession,
    user_id: uuid.UUID,
    email: str | None,
    request: ThreadCreateRequest,
) -> ThreadResponse:
    """Create and commit a thread."""
    thread = await chats.create_thread(session, user_id, email, request.title)
    await session.commit()
    return thread_response(thread)


async def list_threads(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> list[ThreadResponse]:
    """List threads owned by the authenticated user."""
    threads = await chats.list_threads(session, user_id)
    return [thread_response(thread) for thread in threads]


async def find_owned_thread(
    session: AsyncSession,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
) -> ChatThread | None:
    """Find a thread only when it belongs to the authenticated user."""
    return await chats.get_owned_thread(session, user_id, thread_id)


async def thread_messages(
    session: AsyncSession,
    thread: ChatThread,
) -> list[MessageResponse]:
    """Load persisted messages for an owned thread."""
    messages = await chats.list_messages(session, thread)
    return [message_response(message) for message in messages]


async def remove_thread(session: AsyncSession, thread: ChatThread) -> None:
    """Delete and commit an owned thread."""
    await chats.delete_thread(session, thread)
    await session.commit()


async def generate_and_persist_turn(
    session: AsyncSession,
    thread: ChatThread,
    user_content: str,
    is_disconnected: Callable[[], Awaitable[bool]] | None = None,
) -> tuple[GroundedAnswer, uuid.UUID]:
    """Generate, verify, and atomically persist a grounded assistant turn."""
    answer = await answer_question(session, user_content)
    if is_disconnected is not None and await is_disconnected():
        raise asyncio.CancelledError()
    assistant_data: dict[str, object] = {
        "evidence_status": answer.evidence_status,
        "citations": [
            citation.model_dump(mode="json") for citation in answer.citations
        ],
        "sources": [
            passage.model_dump(mode="json") for passage in answer.cited_passages
        ],
    }
    assistant_message = await chats.persist_turn(
        session,
        thread,
        user_content,
        answer.answer,
        assistant_data,
    )
    return answer, assistant_message.id
