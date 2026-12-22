"""documents and chunks: uploaded documents and their searchable passages

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import TSVECTOR

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "documents",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("section_id", sa.Integer(), sa.ForeignKey("sections.id", ondelete="CASCADE")),
        sa.Column("section_label", sa.Text()),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id", ondelete="SET NULL")),
        sa.Column("subject_label", sa.Text()),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("file_format", sa.Text(), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary()),
        sa.Column("status", sa.Text(), nullable=False, server_default="processing"),
        sa.Column("error", sa.Text()),
        sa.Column("page_count", sa.Integer()),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("uploaded_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("uploader_name", sa.Text(), nullable=False),
        sa.Column("uploader_title", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("removed_at", sa.DateTime(timezone=True)),
        sa.Column("removed_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("removed_by_name", sa.Text()),
        sa.Column("removed_reason", sa.Text()),
        sa.CheckConstraint("scope IN ('institute', 'section')", name="documents_scope_valid"),
        sa.CheckConstraint(
            "(scope = 'institute' AND section_id IS NULL AND subject_id IS NULL) "
            "OR (scope = 'section' AND section_id IS NOT NULL)",
            name="documents_scope_section_agree",
        ),
        sa.CheckConstraint("file_format IN ('pdf', 'docx', 'md', 'txt')", name="documents_format_valid"),
        sa.CheckConstraint("status IN ('processing', 'ready', 'failed')", name="documents_status_valid"),
        sa.CheckConstraint("char_length(title) BETWEEN 1 AND 200", name="documents_title_length"),
        sa.CheckConstraint("char_length(file_name) BETWEEN 1 AND 255", name="documents_file_name_length"),
        sa.CheckConstraint("file_size BETWEEN 0 AND 10485760", name="documents_size_valid"),
        sa.CheckConstraint("chunk_count >= 0", name="documents_chunk_count_valid"),
        sa.CheckConstraint(
            "(removed_at IS NULL) = (removed_reason IS NULL) "
            "AND (removed_reason IS NULL OR removed_reason IN ('removed', 'replaced'))",
            name="documents_removal_agrees",
        ),
    )
    op.create_index(
        "documents_live_scope_idx", "documents", ["scope", "section_id"], postgresql_where=sa.text("removed_at IS NULL")
    )
    op.create_index("documents_created_at_idx", "documents", ["created_at"])
    op.create_table(
        "chunks",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("document_id", sa.BigInteger(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("page", sa.Integer()),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("embedding_model", sa.Text(), nullable=False),
        sa.Column("tsv", TSVECTOR(), sa.Computed("to_tsvector('english', text)", persisted=True)),
        sa.UniqueConstraint("document_id", "ordinal", name="chunks_position_key"),
        sa.CheckConstraint("ordinal >= 0", name="chunks_ordinal_valid"),
        sa.CheckConstraint("page IS NULL OR page >= 1", name="chunks_page_valid"),
        sa.CheckConstraint("char_length(text) BETWEEN 1 AND 4000", name="chunks_text_length"),
        sa.CheckConstraint("char_length(embedding_model) >= 1", name="chunks_model_valid"),
    )
    op.create_index("chunks_tsv_idx", "chunks", ["tsv"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_table("chunks")
    op.drop_table("documents")
    # The vector extension is left installed: it is shared by the whole database.
