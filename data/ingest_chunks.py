"""Chunk source documents, create embeddings, and upsert document chunks."""

from __future__ import annotations

# The script adds the backend project to sys.path before importing its settings.
# ruff: noqa: I001

import argparse
import asyncio
import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path

from openai import AsyncOpenAI
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.database.document_chunk import DocumentChunk
from app.database.session import SessionLocal, engine
from app.database.source_document import SourceDocument


DEFAULT_MAX_CHARACTERS = 400
DEFAULT_EMBEDDING_BATCH_SIZE = 32
DEFAULT_DATABASE_BATCH_SIZE = 32


@dataclass(frozen=True, slots=True)
class Chunk:
    """A section-aware Markdown passage."""

    section: str | None
    text: str
    source_start: int
    source_end: int

    @property
    def token_count(self) -> int:
        """Return a deterministic approximation for token budgeting."""
        return len(self.text.split())

    @property
    def checksum(self) -> str:
        """Return the stable content checksum used for idempotent writes."""
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


def parse_args() -> argparse.Namespace:
    """Parse ingestion options."""
    parser = argparse.ArgumentParser(
        description="Chunk source documents and store their embeddings."
    )
    parser.add_argument("--max-characters", type=int, default=DEFAULT_MAX_CHARACTERS)
    parser.add_argument(
        "--embedding-batch-size",
        type=int,
        default=DEFAULT_EMBEDDING_BATCH_SIZE,
    )
    return parser.parse_args()


def is_heading(line: str) -> bool:
    """Return whether a Markdown line is an ATX heading."""
    return line.lstrip().startswith("#")


def split_large_block(
    text: str,
    section: str | None,
    start: int,
    max_characters: int,
) -> list[Chunk]:
    """Split an oversized block at word boundaries."""
    words = text.split()
    chunks: list[Chunk] = []
    current_words: list[str] = []
    current_start = start
    cursor = start

    for word in words:
        if len(word) > max_characters:
            if current_words:
                chunk_text = " ".join(current_words)
                chunks.append(
                    Chunk(
                        section,
                        chunk_text,
                        current_start,
                        current_start + len(chunk_text),
                    )
                )
                current_words = []
            for offset in range(0, len(word), max_characters):
                part = word[offset : offset + max_characters]
                chunks.append(
                    Chunk(section, part, start + offset, start + offset + len(part))
                )
            current_start = cursor
            cursor += 1
            continue
        candidate = " ".join((*current_words, word))
        if current_words and len(candidate) > max_characters:
            chunk_text = " ".join(current_words)
            chunks.append(
                Chunk(
                    section, chunk_text, current_start, current_start + len(chunk_text)
                )
            )
            current_start = cursor
            current_words = [word]
        else:
            current_words.append(word)
        cursor += len(word) + 1

    if current_words:
        chunk_text = " ".join(current_words)
        chunks.append(
            Chunk(section, chunk_text, current_start, current_start + len(chunk_text))
        )
    return chunks


def chunk_markdown(markdown: str, max_characters: int) -> list[Chunk]:
    """Create heading-preserving chunks bounded by character count."""
    if max_characters < 1:
        raise ValueError("max_characters must be positive")

    blocks: list[tuple[str | None, str, int]] = []
    section: str | None = None
    block_lines: list[str] = []
    block_start = 0
    cursor = 0

    def flush_block(end: int) -> None:
        nonlocal block_lines, block_start
        text = "\n".join(block_lines).strip()
        if text:
            blocks.append((section, text, block_start))
        block_lines = []
        block_start = end

    for line in markdown.splitlines(keepends=True):
        line_text = line.rstrip("\r\n")
        if is_heading(line_text):
            flush_block(cursor)
            section = line_text.lstrip("#").strip() or None
            block_start = cursor
            block_lines = [line_text]
        elif line_text.strip():
            if not block_lines:
                block_start = cursor
            block_lines.append(line_text)
        else:
            flush_block(cursor)
        cursor += len(line)
    flush_block(len(markdown))

    chunks: list[Chunk] = []
    current: list[Chunk] = []
    current_length = 0
    for block_section, block_text, block_start in blocks:
        if len(block_text) > max_characters:
            if current:
                chunks.append(merge_chunks(current))
                current = []
                current_length = 0
            chunks.extend(
                split_large_block(
                    block_text, block_section, block_start, max_characters
                )
            )
            continue
        if current and current_length + len(block_text) + 2 > max_characters:
            chunks.append(merge_chunks(current))
            current = []
            current_length = 0
        current.append(
            Chunk(block_section, block_text, block_start, block_start + len(block_text))
        )
        current_length += len(block_text) + 2
    if current:
        chunks.append(merge_chunks(current))
    return chunks


def merge_chunks(chunks: list[Chunk]) -> Chunk:
    """Merge adjacent blocks while retaining the first section and offsets."""
    return Chunk(
        chunks[0].section,
        "\n\n".join(chunk.text for chunk in chunks),
        chunks[0].source_start,
        chunks[-1].source_end,
    )


async def create_embeddings(
    client: AsyncOpenAI,
    texts: list[str],
    batch_size: int,
) -> list[list[float]]:
    """Create embeddings in bounded batches."""
    if batch_size < 1:
        raise ValueError("embedding_batch_size must be positive")
    embeddings: list[list[float]] = []
    total_batches = (len(texts) + batch_size - 1) // batch_size
    for batch_number, start in enumerate(range(0, len(texts), batch_size), start=1):
        if batch_number == 1 or batch_number % 10 == 0 or batch_number == total_batches:
            print(
                f"Embedding batch {batch_number}/{total_batches}",
                flush=True,
            )
        response = await client.embeddings.create(
            model=settings.openai_embedding_model,
            input=texts[start : start + batch_size],
            dimensions=settings.openai_embedding_dimensions,
        )
        batch = sorted(response.data, key=lambda item: item.index)
        embeddings.extend(item.embedding for item in batch)
    return embeddings


async def ingest_chunks(max_characters: int, embedding_batch_size: int) -> int:
    """Chunk every source document, embed passages, and upsert their rows."""
    async with SessionLocal() as session:
        documents = (
            (await session.execute(select(SourceDocument).order_by(SourceDocument.id)))
            .scalars()
            .all()
        )
        if not documents:
            raise RuntimeError(
                "No source documents found; run data/ingest_documents.py first."
            )

        client = AsyncOpenAI(
            base_url=settings.openai_embedding_base_url,
            api_key=settings.openai_embedding_api_key.get_secret_value(),
            timeout=120,
            max_retries=0,
        )
        try:
            total_chunks = 0
            for document in documents:
                chunks = chunk_markdown(document.content_markdown, max_characters)
                print(
                    f"Embedding {document.accession_number}: {len(chunks)} chunk(s)",
                    flush=True,
                )
                embeddings = await create_embeddings(
                    client,
                    [chunk.text for chunk in chunks],
                    embedding_batch_size,
                )
                if len(embeddings) != len(chunks):
                    raise RuntimeError(
                        f"Embedding count mismatch for {document.accession_number}"
                    )
                if any(
                    len(embedding) != settings.openai_embedding_dimensions
                    for embedding in embeddings
                ):
                    raise ValueError(
                        f"Embedding dimensions do not match configured "
                        f"{settings.openai_embedding_dimensions}"
                    )

                await session.execute(
                    delete(DocumentChunk).where(
                        DocumentChunk.document_id == document.id
                    )
                )
                values = [
                    {
                        "document_id": document.id,
                        "chunk_index": index,
                        "section": chunk.section,
                        "source_start": chunk.source_start,
                        "source_end": chunk.source_end,
                        "chunk_text": chunk.text,
                        "token_count": chunk.token_count,
                        "metadata": {"checksum": chunk.checksum},
                        "embedding": embedding,
                    }
                    for index, (chunk, embedding) in enumerate(
                        zip(chunks, embeddings, strict=True)
                    )
                ]
                for start in range(0, len(values), DEFAULT_DATABASE_BATCH_SIZE):
                    await session.execute(
                        insert(DocumentChunk).values(
                            values[start : start + DEFAULT_DATABASE_BATCH_SIZE]
                        )
                    )
                await session.commit()
                total_chunks += len(values)
                print(
                    f"Processed {document.accession_number}: {len(values)} chunk(s)",
                    flush=True,
                )
        finally:
            await client.close()
    await engine.dispose()
    return total_chunks


async def run(max_characters: int, embedding_batch_size: int) -> None:
    """Run chunking and embedding ingestion."""
    count = await ingest_chunks(max_characters, embedding_batch_size)
    print(f"Upserted {count} document chunk(s)")


if __name__ == "__main__":
    arguments = parse_args()
    asyncio.run(run(arguments.max_characters, arguments.embedding_batch_size))
