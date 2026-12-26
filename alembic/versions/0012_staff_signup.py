"""staff_signups: requests for a staff account waiting for the admin, and the switch that allows them

Revision ID: 0012
Revises: 0011
"""
import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "institute",
        sa.Column("staff_signup_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_table(
        "staff_signups",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("login_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("char_length(login_id) BETWEEN 1 AND 100", name="staff_signups_login_id_length"),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 200", name="staff_signups_name_length"),
        sa.CheckConstraint("char_length(title) BETWEEN 1 AND 60", name="staff_signups_title_length"),
    )
    op.execute("CREATE UNIQUE INDEX staff_signups_login_id_lower_key ON staff_signups (lower(login_id))")


def downgrade() -> None:
    op.drop_table("staff_signups")
    op.drop_column("institute", "staff_signup_enabled")
