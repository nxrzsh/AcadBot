"""suggested_questions: questions a document can answer, with the stored answer and its vector

Revision ID: 0011
Revises: 0010
"""
import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "suggested_questions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("document_id", sa.BigInteger(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("sources", JSONB(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("embedding_model", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("document_id", "ordinal", name="suggested_questions_position_key"),
        sa.CheckConstraint("ordinal >= 0", name="suggested_questions_ordinal_valid"),
        sa.CheckConstraint("char_length(question) BETWEEN 1 AND 300", name="suggested_questions_question_length"),
        sa.CheckConstraint("char_length(answer) BETWEEN 1 AND 2000", name="suggested_questions_answer_length"),
        sa.CheckConstraint("char_length(embedding_model) >= 1", name="suggested_questions_model_valid"),
    )


def downgrade() -> None:
    op.drop_table("suggested_questions")
