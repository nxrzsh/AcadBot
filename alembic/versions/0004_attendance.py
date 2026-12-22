"""attendance and its upload audit trail

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "attendance_uploads",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("uploaded_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("uploader_name", sa.Text(), nullable=False),
        sa.Column("uploader_title", sa.Text()),
        sa.Column("section_id", sa.Integer(), sa.ForeignKey("sections.id", ondelete="SET NULL")),
        sa.Column("section_label", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id", ondelete="SET NULL")),
        sa.Column("subject_label", sa.Text(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("file_format", sa.Text(), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("rows_accepted", sa.Integer(), nullable=False),
        sa.Column("rows_skipped", sa.Integer(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("file_format IN ('csv', 'xlsx', 'pdf')", name="attendance_uploads_format_valid"),
        sa.CheckConstraint("file_size >= 0", name="attendance_uploads_size_valid"),
        sa.CheckConstraint("rows_accepted >= 0", name="attendance_uploads_accepted_valid"),
        sa.CheckConstraint("rows_skipped >= 0", name="attendance_uploads_skipped_valid"),
    )
    op.create_index("attendance_uploads_created_at_idx", "attendance_uploads", ["created_at"])

    op.create_table(
        "attendance",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("student_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("classes_held", sa.Integer(), nullable=False),
        sa.Column("classes_attended", sa.Integer(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("upload_id", sa.BigInteger(), sa.ForeignKey("attendance_uploads.id", ondelete="SET NULL")),
        sa.UniqueConstraint("student_id", "subject_id", name="attendance_student_subject_key"),
        sa.CheckConstraint("classes_held BETWEEN 0 AND 5000", name="attendance_held_range"),
        sa.CheckConstraint("classes_attended BETWEEN 0 AND classes_held", name="attendance_attended_range"),
    )
    op.create_index("attendance_subject_id_idx", "attendance", ["subject_id"])


def downgrade() -> None:
    op.drop_table("attendance")
    op.drop_table("attendance_uploads")
