"""structure: levels, sections, subjects, students, assignments

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "levels",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="levels_name_length"),
    )
    op.create_index("levels_name_lower_key", "levels", [sa.text("lower(name)")], unique=True)

    op.create_table(
        "sections",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("level_id", sa.Integer(), sa.ForeignKey("levels.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="sections_name_length"),
    )
    op.create_index(
        "sections_level_name_lower_key", "sections", ["level_id", sa.text("lower(name)")], unique=True
    )

    op.create_table(
        "subjects",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("code", sa.Text()),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="subjects_name_length"),
        sa.CheckConstraint("code IS NULL OR char_length(code) BETWEEN 1 AND 20", name="subjects_code_length"),
    )
    op.create_index("subjects_name_lower_key", "subjects", [sa.text("lower(name)")], unique=True)

    op.create_table(
        "students",
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("section_id", sa.Integer(), sa.ForeignKey("sections.id", ondelete="RESTRICT"), nullable=False),
    )
    op.create_index("students_section_id_idx", "students", ["section_id"])

    op.create_table(
        "assignments",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("staff_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_id", sa.Integer(), sa.ForeignKey("sections.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("staff_id", "section_id", "subject_id", name="assignments_unique"),
    )
    op.create_index("assignments_section_id_idx", "assignments", ["section_id"])


def downgrade() -> None:
    op.drop_table("assignments")
    op.drop_table("students")
    op.drop_table("subjects")
    op.drop_table("sections")
    op.drop_table("levels")
