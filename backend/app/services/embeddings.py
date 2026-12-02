"""Embedding service for local Studio LM and OpenAI-compatible endpoints."""

from openai import AsyncOpenAI

from app.config import settings

async def create_embedding(text: str) -> list[float]:
    """Create an embedding vector for text using the configured provider."""
    client = AsyncOpenAI(
        base_url=settings.openai_embedding_base_url,
        api_key=settings.openai_embedding_api_key.get_secret_value(),
        timeout=120,
        max_retries=0,
    )
    try:
        response = await client.embeddings.create(
            model=settings.openai_embedding_model,
            input=text,
            dimensions=settings.openai_embedding_dimensions,
        )
    finally:
        await client.close()

    embedding = response.data[0].embedding
    return embedding
