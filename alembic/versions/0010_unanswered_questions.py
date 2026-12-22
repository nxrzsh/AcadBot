"""unanswered_questions: what the assistant could not answer, with no link to who asked

Revision ID: 0010
Revises: 0009
"""
import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "unanswered_questions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("asked_on", sa.Date(), nullable=False),
        sa.Column("section_id", sa.Integer(), sa.ForeignKey("sections.id", ondelete="SET NULL")),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("times_asked", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint("char_length(question) BETWEEN 1 AND 2000", name="unanswered_question_length"),
        sa.CheckConstraint("times_asked >= 1", name="unanswered_times_asked_valid"),
    )
    op.execute(
        "CREATE UNIQUE INDEX unanswered_same_question_key ON unanswered_questions "
        "(asked_on, (COALESCE(section_id, 0)), (md5(lower(btrim(regexp_replace(question, '\\s+', ' ', 'g'))))))"
    )


def downgrade() -> None:
    op.drop_table("unanswered_questions")
