"""Embedding service tests."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.config import settings
from app.services import embeddings


def test_create_embedding_uses_configured_local_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Send configured model and dimension without provider-specific options."""
    client = MagicMock()
    client.embeddings.create = AsyncMock(
        return_value=MagicMock(data=[MagicMock(embedding=[0.1] * 1024)])
    )
    client.close = AsyncMock()
    client_factory = MagicMock(return_value=client)
    monkeypatch.setattr(embeddings, "AsyncOpenAI", client_factory)

    vector = asyncio.run(embeddings.create_embedding("sample text"))

    assert len(vector) == 1024
    client_factory.assert_called_once_with(
        base_url=settings.openai_embedding_base_url,
        api_key=settings.openai_embedding_api_key.get_secret_value(),
        timeout=120,
        max_retries=0,
    )
    client.embeddings.create.assert_awaited_once_with(
        model=settings.openai_embedding_model,
        input="sample text",
        dimensions=1024,
    )
    client.close.assert_awaited_once()
