"""Database projection shared by filing passage queries."""

from sqlalchemy import select
from sqlalchemy.orm import defer
from sqlalchemy.sql import ColumnElement, Select

from app.database.document_chunk import DocumentChunk
from app.database.source_document import SourceDocument


def select_passages(*scores: ColumnElement[float]) -> Select:
    """Fetch passage rows without transferring the full filing or search indexes."""
    return (
        select(DocumentChunk, SourceDocument, *scores)
        .join(SourceDocument, DocumentChunk.document_id == SourceDocument.id)
        .options(
            defer(SourceDocument.content_markdown),
            defer(DocumentChunk.embedding),
            defer(DocumentChunk.search_vector),
        )
    )
