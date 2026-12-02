"""Use 1024-dimensional Qwen3 embeddings."""

from collections.abc import Sequence

from alembic import op

revision = "0006_qwen3_1024_embeddings"
down_revision = "0005_nemotron_4096_embeddings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Resize chunk vectors and rebuild the cosine HNSW index."""
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw")
    op.execute(
        "UPDATE document_chunks SET embedding = NULL WHERE embedding IS NOT NULL"
    )
    op.execute("ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector(1024)")
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    """Restore 4096 dimensions and its binary-quantized HNSW index."""
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw")
    op.execute(
        "UPDATE document_chunks SET embedding = NULL WHERE embedding IS NOT NULL"
    )
    op.execute("ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector(4096)")
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw "
        "((binary_quantize(embedding)::bit(4096)) bit_hamming_ops)"
    )
