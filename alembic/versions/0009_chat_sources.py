"""chat_messages.sources: the document passages an answer cited

Revision ID: 0009
Revises: 0008
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("sources", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_messages", "sources")
