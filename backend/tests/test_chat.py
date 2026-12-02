"""Unit tests for grounded chat streaming helpers."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api.v1.chat import _token_chunks
from app.assistant.outputs import GroundedAnswer
from app.chat.schemas import MessageResponse
from app.chat.service import generate_and_persist_turn
from app.database.chat_thread import ChatThread


def test_token_chunks_preserve_answer_text() -> None:
    """SSE token chunks cover the complete response without changing text."""
    answer = "Evidence supports this conclusion across the available filing."

    chunks = _token_chunks(answer, size=10)

    assert "".join(chunks) == answer
    assert all(len(chunk) <= 10 for chunk in chunks)


def test_message_response_includes_persisted_evidence_metadata() -> None:
    """Thread history exposes citation data saved with assistant messages."""
    message_data = {
        "citations": [
            {"marker": "[1]", "chunk_id": str(uuid.uuid4()), "quote": "A quote"}
        ],
        "sources": [{"source_url": "https://www.sec.gov/"}],
    }
    message = SimpleNamespace(
        id=uuid.uuid4(),
        role="assistant",
        content="An answer [1].",
        created_at=datetime.now(UTC),
        message_data=message_data,
    )

    response = MessageResponse.model_validate(message, from_attributes=True)

    assert response.message_data == message_data


@pytest.mark.asyncio
async def test_generate_and_persist_turn_stores_answer_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The verified answer and source metadata are stored with the assistant turn."""
    answer = GroundedAnswer(
        answer="The filing reports a 10 percent increase [1].",
        evidence_status="sufficient",
        citations=[],
        cited_passages=[],
    )
    thread = ChatThread(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Test",
    )
    session = AsyncMock()
    message_id = uuid.uuid4()
    assistant_message = AsyncMock()
    assistant_message.id = message_id
    persist_turn = AsyncMock(return_value=assistant_message)

    async def fake_answer_question(
        session: object,
        question: str,
    ) -> GroundedAnswer:
        assert question == "What increased?"
        return answer

    monkeypatch.setattr(
        "app.chat.service.answer_question",
        fake_answer_question,
    )
    monkeypatch.setattr(
        "app.chat.service.chats.persist_turn",
        persist_turn,
    )

    result, returned_message_id = await generate_and_persist_turn(
        session,
        thread,
        "What increased?",
    )

    assert result is answer
    assert returned_message_id == message_id
    persist_turn.assert_awaited_once()
