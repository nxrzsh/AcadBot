"""chat: per-student state and messages

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_state",
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("summarized_upto", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_seq", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint("next_seq >= 1", name="chat_state_next_seq_valid"),
        sa.CheckConstraint("summarized_upto >= 0", name="chat_state_summarized_upto_valid"),
    )
    op.create_table(
        "chat_messages",
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("seq", sa.Integer(), primary_key=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="chat_messages_role_valid"),
        sa.CheckConstraint("char_length(content) BETWEEN 1 AND 20000", name="chat_messages_content_length"),
        sa.CheckConstraint("seq >= 1", name="chat_messages_seq_valid"),
    )


def downgrade() -> None:
    op.drop_table("chat_messages")
    op.drop_table("chat_state")
