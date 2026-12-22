"""institute.staff_font and institute.student_font: the frontend's look for each side

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("institute", sa.Column("staff_font", sa.Text(), nullable=False, server_default="plain"))
    op.add_column("institute", sa.Column("student_font", sa.Text(), nullable=False, server_default="pixel"))
    op.create_check_constraint("institute_staff_font_valid", "institute", "staff_font IN ('plain', 'pixel')")
    op.create_check_constraint("institute_student_font_valid", "institute", "student_font IN ('plain', 'pixel')")


def downgrade() -> None:
    op.drop_constraint("institute_student_font_valid", "institute")
    op.drop_constraint("institute_staff_font_valid", "institute")
    op.drop_column("institute", "student_font")
    op.drop_column("institute", "staff_font")
