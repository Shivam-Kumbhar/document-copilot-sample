"""Tests for chat persistence ordering."""

import uuid
from unittest.mock import AsyncMock, Mock

import pytest

from app.database.chat_thread import ChatThread
from app.database.chats import create_thread
from app.database.user import User


@pytest.mark.asyncio
async def test_create_thread_flushes_new_user_first() -> None:
    operations: list[str] = []
    session = AsyncMock()
    session.get.return_value = None
    session.add = Mock(
        side_effect=lambda value: operations.append(
            "add user" if isinstance(value, User) else "add thread"
        )
    )
    session.flush.side_effect = lambda: operations.append("flush")

    await create_thread(session, uuid.uuid4(), "analyst@example.com", "Research")

    assert operations == ["add user", "flush", "add thread", "flush"]
    session.refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_thread_does_not_flush_existing_user_early() -> None:
    operations: list[str] = []
    session = AsyncMock()
    session.get.return_value = User(id=uuid.uuid4(), email="analyst@example.com")
    session.add = Mock(
        side_effect=lambda value: operations.append(
            "add thread" if isinstance(value, ChatThread) else "add user"
        )
    )
    session.flush.side_effect = lambda: operations.append("flush")

    await create_thread(session, session.get.return_value.id, "analyst@example.com", "Research")

    assert operations == ["add thread", "flush"]
