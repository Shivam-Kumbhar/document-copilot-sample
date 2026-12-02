"""Persistence helpers for chat threads and messages."""

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.chat_message import ChatMessage
from app.database.chat_thread import ChatThread
from app.database.user import User


async def ensure_user(
    session: AsyncSession,
    user_id: uuid.UUID,
    email: str | None,
) -> None:
    """Create the local user record when Supabase Auth has authenticated them."""
    user = await session.get(User, user_id)
    if user is None:
        session.add(User(id=user_id, email=email))
    elif email is not None and user.email != email:
        user.email = email


async def create_thread(
    session: AsyncSession,
    user_id: uuid.UUID,
    email: str | None,
    title: str | None,
) -> ChatThread:
    """Create a thread owned by an authenticated user."""
    await ensure_user(session, user_id, email)
    thread = ChatThread(user_id=user_id, title=title)
    session.add(thread)
    await session.flush()
    await session.refresh(thread)
    return thread


async def list_threads(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> Sequence[ChatThread]:
    """Return threads owned by the authenticated user."""
    result = await session.execute(
        select(ChatThread)
        .where(ChatThread.user_id == user_id)
        .order_by(ChatThread.updated_at.desc())
    )
    return result.scalars().all()


async def get_owned_thread(
    session: AsyncSession,
    user_id: uuid.UUID,
    thread_id: uuid.UUID,
) -> ChatThread | None:
    """Return an owned thread or ``None`` when it does not exist."""
    result = await session.execute(
        select(ChatThread).where(
            ChatThread.id == thread_id,
            ChatThread.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()


async def list_messages(
    session: AsyncSession,
    thread: ChatThread,
) -> Sequence[ChatMessage]:
    """Return a thread's messages in chronological order."""
    result = await session.execute(
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread.id)
        .order_by(ChatMessage.created_at.asc())
    )
    return result.scalars().all()


async def delete_thread(session: AsyncSession, thread: ChatThread) -> None:
    """Delete an owned thread and its cascading messages."""
    await session.execute(delete(ChatThread).where(ChatThread.id == thread.id))


async def persist_turn(
    session: AsyncSession,
    thread: ChatThread,
    user_content: str,
    assistant_content: str,
    assistant_data: dict[str, object] | None = None,
) -> ChatMessage:
    """Persist a completed user/assistant turn in one transaction."""
    user_message = ChatMessage(
        thread_id=thread.id,
        role="user",
        content=user_content,
    )
    assistant_message = ChatMessage(
        thread_id=thread.id,
        role="assistant",
        content=assistant_content,
        message_data=assistant_data,
    )
    session.add_all([user_message, assistant_message])
    await session.flush()
    await session.commit()
    await session.refresh(assistant_message)
    return assistant_message
