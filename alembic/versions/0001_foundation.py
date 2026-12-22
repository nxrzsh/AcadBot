"""foundation: institute, users, ai_settings

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "institute",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("institute_type", sa.Text(), nullable=False),
        sa.Column("term_label", sa.Text(), nullable=False),
        sa.Column("attendance_threshold", sa.SmallInteger(), nullable=False, server_default="75"),
        sa.Column("staff_can_upload_institute_docs", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("logo_bytes", sa.LargeBinary()),
        sa.Column("logo_type", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="institute_single_row"),
        sa.CheckConstraint(
            "institute_type IN ('school', 'university', 'institute')", name="institute_type_valid"
        ),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 200", name="institute_name_length"),
        sa.CheckConstraint("char_length(term_label) BETWEEN 1 AND 40", name="institute_term_label_length"),
        sa.CheckConstraint("attendance_threshold BETWEEN 0 AND 100", name="institute_threshold_range"),
        sa.CheckConstraint(
            "logo_type IS NULL OR logo_type IN ('image/png', 'image/jpeg', 'image/webp')",
            name="institute_logo_type_valid",
        ),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("login_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("title", sa.Text()),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('admin', 'staff', 'student')", name="users_role_valid"),
        sa.CheckConstraint(
            "title IS NULL OR char_length(title) BETWEEN 1 AND 60", name="users_title_length"
        ),
    )
    op.create_index("users_login_id_lower_key", "users", [sa.text("lower(login_id)")], unique=True)
    op.create_table(
        "ai_settings",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("api_key_encrypted", sa.LargeBinary()),
        sa.Column("updated_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ai_settings_single_row"),
        sa.CheckConstraint(
            "provider IN ('openai', 'gemini', 'anthropic', 'deepseek', 'groq')",
            name="ai_settings_provider_valid",
        ),
    )


def downgrade() -> None:
    op.drop_table("ai_settings")
    op.drop_index("users_login_id_lower_key", table_name="users")
    op.drop_table("users")
    op.drop_table("institute")
