"""institute.info_text: what the admin wants the bot to be able to tell students

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("institute", sa.Column("info_text", sa.Text(), nullable=False, server_default=""))
    op.create_check_constraint("institute_info_text_length", "institute", "char_length(info_text) <= 4000")


def downgrade() -> None:
    op.drop_constraint("institute_info_text_length", "institute")
    op.drop_column("institute", "info_text")
