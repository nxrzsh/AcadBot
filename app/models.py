from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Role(StrEnum):
    admin = "admin"
    staff = "staff"
    student = "student"


INSTITUTE_TYPES = ("school", "university", "institute")
LOGO_TYPES = ("image/png", "image/jpeg", "image/webp")
PROVIDER_NAMES = ("openai", "gemini", "anthropic", "deepseek", "groq")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Base(DeclarativeBase):
    pass


class Institute(Base):
    """Exactly one row (id = 1): the institution this deployment serves."""

    __tablename__ = "institute"
    __table_args__ = (
        CheckConstraint("id = 1", name="institute_single_row"),
        CheckConstraint(_in("institute_type", INSTITUTE_TYPES), name="institute_type_valid"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 200", name="institute_name_length"),
        CheckConstraint("char_length(term_label) BETWEEN 1 AND 40", name="institute_term_label_length"),
        CheckConstraint("attendance_threshold BETWEEN 0 AND 100", name="institute_threshold_range"),
        CheckConstraint(
            "logo_type IS NULL OR " + _in("logo_type", LOGO_TYPES), name="institute_logo_type_valid"
        ),
    )

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1)
    name: Mapped[str] = mapped_column(Text)
    institute_type: Mapped[str] = mapped_column(Text)
    term_label: Mapped[str] = mapped_column(Text)
    attendance_threshold: Mapped[int] = mapped_column(SmallInteger, default=75, server_default="75")
    staff_can_upload_institute_docs: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true")
    )
    logo_bytes: Mapped[bytes | None] = mapped_column(LargeBinary)
    logo_type: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in("role", tuple(r.value for r in Role)), name="users_role_valid"),
        CheckConstraint(
            "title IS NULL OR char_length(title) BETWEEN 1 AND 60", name="users_title_length"
        ),
        Index("users_login_id_lower_key", text("lower(login_id)"), unique=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    login_id: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    # Bumped whenever the password changes or is reset; tokens carry the value they were issued
    # with, so every older token stops working at once.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AISettings(Base):
    """Exactly one row (id = 1): the provider the admin chose."""

    __tablename__ = "ai_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ai_settings_single_row"),
        CheckConstraint(_in("provider", PROVIDER_NAMES), name="ai_settings_provider_valid"),
    )

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1)
    provider: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    api_key_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Level(Base):
    """A class, semester or whatever the institute calls its teaching levels."""

    __tablename__ = "levels"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="levels_name_length"),
        Index("levels_name_lower_key", text("lower(name)"), unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text)


class Section(Base):
    __tablename__ = "sections"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="sections_name_length"),
        Index("sections_level_name_lower_key", "level_id", text("lower(name)"), unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    level_id: Mapped[int] = mapped_column(Integer, ForeignKey("levels.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(Text)


class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="subjects_name_length"),
        CheckConstraint(
            "code IS NULL OR char_length(code) BETWEEN 1 AND 20", name="subjects_code_length"
        ),
        Index("subjects_name_lower_key", text("lower(name)"), unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text)
    code: Mapped[str | None] = mapped_column(Text)


class Student(Base):
    """Extra data for users with the student role: the one section they belong to."""

    __tablename__ = "students"
    __table_args__ = (Index("students_section_id_idx", "section_id"),)

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    section_id: Mapped[int] = mapped_column(Integer, ForeignKey("sections.id", ondelete="RESTRICT"))


class Assignment(Base):
    """A staff member teaches a subject in a section. Their scope is the sections they appear in."""

    __tablename__ = "assignments"
    __table_args__ = (
        UniqueConstraint("staff_id", "section_id", "subject_id", name="assignments_unique"),
        Index("assignments_section_id_idx", "section_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    section_id: Mapped[int] = mapped_column(Integer, ForeignKey("sections.id", ondelete="RESTRICT"))
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"))
