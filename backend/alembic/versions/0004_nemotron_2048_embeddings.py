"""Use 2048-dimensional Nemotron 3.5 Embed vectors."""

from collections.abc import Sequence

from alembic import op

revision = "0004_nemotron_2048_embeddings"
down_revision = "0003_expand_section_to_text"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Resize the chunk vector column and rebuild its HNSW index."""
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw")
    op.execute("ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector(2048)")
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw "
        "((embedding::halfvec(2048)) halfvec_cosine_ops)"
    )


def downgrade() -> None:
    """Restore the 768-dimensional vector column and HNSW index."""
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw")
    op.execute("ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector(768)")
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
    )
