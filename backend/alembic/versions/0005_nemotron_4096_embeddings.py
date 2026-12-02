"""Use 4096-dimensional Nemotron 3.5 Embed vectors."""

from collections.abc import Sequence

from alembic import op

revision = "0005_nemotron_4096_embeddings"
down_revision = "0004_nemotron_2048_embeddings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Resize chunk vectors and index their binary quantization."""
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


def downgrade() -> None:
    """Restore 2048 dimensions, requiring chunk embeddings to be regenerated."""
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw")
    op.execute(
        "UPDATE document_chunks SET embedding = NULL WHERE embedding IS NOT NULL"
    )
    op.execute("ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector(2048)")
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw "
        "((embedding::halfvec(2048)) halfvec_cosine_ops)"
    )
