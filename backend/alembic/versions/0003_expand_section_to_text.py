"""Expand section column in document_chunks to Text."""

from collections.abc import Sequence

from alembic import op

revision = "0003_expand_section_to_text"
down_revision = "0002_nomic_768_embeddings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Change section column type from varchar(300) to text."""
    op.execute(
        "ALTER TABLE document_chunks "
        "ALTER COLUMN section TYPE text"
    )


def downgrade() -> None:
    """Restore section column type to varchar(300)."""
    op.execute(
        "ALTER TABLE document_chunks "
        "ALTER COLUMN section TYPE varchar(300)"
    )
