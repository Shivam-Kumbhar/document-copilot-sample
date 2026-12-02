"""Unit tests for grounded chat streaming helpers."""

import asyncio
import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.chat import stream_chat
from app.assistant.outputs import Citation, GroundedAnswer
from app.chat.schemas import ChatRequest, MessageResponse
from app.chat.service import generate_and_persist_turn
from app.database.chat_thread import ChatThread


def _frames(response_text: str) -> list[tuple[str, dict[str, object]]]:
    return [
        (
            event_line.removeprefix("event: "),
            json.loads(data_line.removeprefix("data: ")),
        )
        for frame in response_text.strip().split("\n\n")
        for event_line, data_line in [frame.split("\n")]
    ]


@pytest.mark.asyncio
async def test_stream_sends_only_completed_verified_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    thread = ChatThread(id=uuid.uuid4(), user_id=uuid.uuid4(), title="Test")
    session = AsyncMock()
    answer = GroundedAnswer(
        answer="Revenue increased [1].",
        evidence_status="sufficient",
        citations=[
            Citation(marker="[1]", chunk_id=uuid.uuid4(), quote="Revenue increased")
        ],
        cited_passages=[],
    )
    message_id = uuid.uuid4()
    find_thread = AsyncMock(return_value=thread)
    generate = AsyncMock(return_value=(answer, message_id))
    monkeypatch.setattr("app.api.v1.chat.find_owned_thread", find_thread)
    monkeypatch.setattr("app.api.v1.chat.generate_and_persist_turn", generate)

    response = await stream_chat(
        ChatRequest(thread_id=thread.id, message="What changed?"),
        SimpleNamespace(id=thread.user_id),
        session,
        SimpleNamespace(is_disconnected=AsyncMock(return_value=False)),
    )

    assert response.media_type == "text/event-stream"
    frames = _frames("".join([frame async for frame in response.body_iterator]))
    assert [name for name, _ in frames] == ["answer", "citation", "sources", "done"]
    assert frames[0][1] == {"text": answer.answer}
    assert frames[1][1] == answer.citations[0].model_dump(mode="json")
    assert frames[2][1] == {"passages": []}
    assert frames[3][1] == {
        "thread_id": str(thread.id),
        "message_id": str(message_id),
        "evidence_status": "sufficient",
    }
    generate.assert_awaited_once()


@pytest.mark.parametrize(
    ("failure", "status_code"),
    [(TimeoutError(), 502), (SQLAlchemyError(), 503)],
)
@pytest.mark.asyncio
async def test_stream_failures_do_not_emit_success_events(
    monkeypatch: pytest.MonkeyPatch,
    failure: Exception,
    status_code: int,
) -> None:
    thread = ChatThread(id=uuid.uuid4(), user_id=uuid.uuid4(), title="Test")
    session = AsyncMock()
    monkeypatch.setattr(
        "app.api.v1.chat.find_owned_thread", AsyncMock(return_value=thread)
    )
    monkeypatch.setattr(
        "app.api.v1.chat.generate_and_persist_turn", AsyncMock(side_effect=failure)
    )

    with pytest.raises(HTTPException) as raised:
        await stream_chat(
            ChatRequest(thread_id=thread.id, message="What changed?"),
            SimpleNamespace(id=thread.user_id),
            session,
            SimpleNamespace(is_disconnected=AsyncMock(return_value=False)),
        )

    assert raised.value.status_code == status_code
    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_cancelled_stream_rolls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    thread = ChatThread(id=uuid.uuid4(), user_id=uuid.uuid4(), title="Test")
    session = AsyncMock()
    monkeypatch.setattr(
        "app.api.v1.chat.find_owned_thread", AsyncMock(return_value=thread)
    )
    monkeypatch.setattr(
        "app.api.v1.chat.generate_and_persist_turn",
        AsyncMock(side_effect=asyncio.CancelledError),
    )

    with pytest.raises(asyncio.CancelledError):
        await stream_chat(
            ChatRequest(thread_id=thread.id, message="What changed?"),
            SimpleNamespace(id=thread.user_id),
            session,
            SimpleNamespace(is_disconnected=AsyncMock(return_value=True)),
        )

    session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_disconnected_request_is_not_persisted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    thread = ChatThread(id=uuid.uuid4(), user_id=uuid.uuid4(), title="Test")
    answer = GroundedAnswer(
        answer="Completed", evidence_status="insufficient", citations=[]
    )
    monkeypatch.setattr(
        "app.chat.service.answer_question", AsyncMock(return_value=answer)
    )
    persist = AsyncMock()
    monkeypatch.setattr("app.chat.service.chats.persist_turn", persist)

    with pytest.raises(asyncio.CancelledError):
        await generate_and_persist_turn(
            AsyncMock(), thread, "Question", AsyncMock(return_value=True)
        )

    persist.assert_not_awaited()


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
