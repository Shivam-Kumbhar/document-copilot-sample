"""Qwen3 embedding client owned by the retrieval engine."""

from openai import AsyncOpenAI

from app.config import settings

_client: AsyncOpenAI | None = None


def get_client() -> AsyncOpenAI:
    """Return the shared OpenAI-compatible embedding client."""
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            base_url=settings.openai_embedding_base_url,
            api_key=settings.openai_embedding_api_key.get_secret_value(),
            timeout=30,
            max_retries=2,
        )
    return _client


async def get_embedding(text: str) -> list[float]:
    """Create a configured 1024-dimensional query embedding."""
    response = await get_client().embeddings.create(
        model=settings.openai_embedding_model,
        input=[text],
        dimensions=settings.openai_embedding_dimensions,
    )
    return response.data[0].embedding
