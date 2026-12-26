from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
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
from pgvector.sqlalchemy import Vector
from sqlalchemy import Computed
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Role(StrEnum):
    admin = "admin"
    staff = "staff"
    student = "student"


INSTITUTE_TYPES = ("school", "university", "institute")
LOGO_TYPES = ("image/png", "image/jpeg", "image/webp")
PROVIDER_NAMES = ("openai", "gemini", "anthropic", "deepseek", "groq")
DOCUMENT_FORMATS = ("pdf", "docx", "md", "txt")
DOCUMENT_SCOPES = ("institute", "section")
DOCUMENT_STATUSES = ("processing", "ready", "failed")
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
EMBEDDING_DIM = 384  # fixed by the embedding model; changing the model means a migration and re-ingest


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Base(DeclarativeBase):
    pass


FONTS = ("plain", "pixel")


class Institute(Base):
    """Exactly one row (id = 1): the institution this deployment serves."""

    __tablename__ = "institute"
    __table_args__ = (
        CheckConstraint("id = 1", name="institute_single_row"),
        CheckConstraint(_in("institute_type", INSTITUTE_TYPES), name="institute_type_valid"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 200", name="institute_name_length"),
        CheckConstraint("char_length(term_label) BETWEEN 1 AND 40", name="institute_term_label_length"),
        CheckConstraint("attendance_threshold BETWEEN 0 AND 100", name="institute_threshold_range"),
        CheckConstraint("char_length(info_text) <= 4000", name="institute_info_text_length"),
        CheckConstraint(
            "logo_type IS NULL OR " + _in("logo_type", LOGO_TYPES), name="institute_logo_type_valid"
        ),
        CheckConstraint(_in("staff_font", FONTS), name="institute_staff_font_valid"),
        CheckConstraint(_in("student_font", FONTS), name="institute_student_font_valid"),
    )

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1)
    name: Mapped[str] = mapped_column(Text)
    institute_type: Mapped[str] = mapped_column(Text)
    term_label: Mapped[str] = mapped_column(Text)
    attendance_threshold: Mapped[int] = mapped_column(SmallInteger, default=75, server_default="75")
    staff_can_upload_institute_docs: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true")
    )
    # Whether the sign-in page offers "request a staff account". Off until the admin turns it on.
    staff_signup_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # What the admin wants the bot to be able to tell students: rules, timings, contacts.
    info_text: Mapped[str] = mapped_column(Text, default="", server_default="")
    # The look of the web frontend for each side: "plain" is an easy-to-read font, "pixel" the retro one.
    staff_font: Mapped[str] = mapped_column(Text, default="plain", server_default="plain")
    student_font: Mapped[str] = mapped_column(Text, default="pixel", server_default="pixel")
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


UPLOAD_FORMATS = ("csv", "xlsx", "pdf")
MAX_CLASSES = 5000


class AttendanceUpload(Base):
    """Audit trail: one row per confirmed attendance upload.

    The names are copied in as text because the live rows can be renamed or deleted later, and an
    audit entry must keep saying what was true at the time.
    """

    __tablename__ = "attendance_uploads"
    __table_args__ = (
        CheckConstraint(_in("file_format", UPLOAD_FORMATS), name="attendance_uploads_format_valid"),
        CheckConstraint("file_size >= 0", name="attendance_uploads_size_valid"),
        CheckConstraint("rows_accepted >= 0", name="attendance_uploads_accepted_valid"),
        CheckConstraint("rows_skipped >= 0", name="attendance_uploads_skipped_valid"),
        Index("attendance_uploads_created_at_idx", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    uploaded_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    uploader_name: Mapped[str] = mapped_column(Text)
    uploader_title: Mapped[str | None] = mapped_column(Text)
    section_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sections.id", ondelete="SET NULL"))
    section_label: Mapped[str] = mapped_column(Text)
    subject_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="SET NULL"))
    subject_label: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str] = mapped_column(Text)
    file_format: Mapped[str] = mapped_column(Text)
    file_size: Mapped[int] = mapped_column(Integer)
    rows_accepted: Mapped[int] = mapped_column(Integer)
    rows_skipped: Mapped[int] = mapped_column(Integer)
    as_of_date: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Attendance(Base):
    """A student's attendance in one subject, as of a date. A new upload replaces the row."""

    __tablename__ = "attendance"
    __table_args__ = (
        UniqueConstraint("student_id", "subject_id", name="attendance_student_subject_key"),
        CheckConstraint(
            f"classes_held BETWEEN 0 AND {MAX_CLASSES}", name="attendance_held_range"
        ),
        CheckConstraint("classes_attended BETWEEN 0 AND classes_held", name="attendance_attended_range"),
        Index("attendance_subject_id_idx", "subject_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"))
    classes_held: Mapped[int] = mapped_column(Integer)
    classes_attended: Mapped[int] = mapped_column(Integer)
    as_of_date: Mapped[date] = mapped_column(Date)
    upload_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("attendance_uploads.id", ondelete="SET NULL")
    )


CHAT_ROLES = ("user", "assistant")
MAX_MESSAGE_CHARS = 20000


class ChatState(Base):
    """Per-student chat bookkeeping: the stored summary and the next message number to hand out."""

    __tablename__ = "chat_state"
    __table_args__ = (
        CheckConstraint("next_seq >= 1", name="chat_state_next_seq_valid"),
        CheckConstraint("summarized_upto >= 0", name="chat_state_summarized_upto_valid"),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Messages numbered below this are folded into the summary; this one and later are sent verbatim.
    summarized_upto: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_seq: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint(_in("role", CHAT_ROLES), name="chat_messages_role_valid"),
        CheckConstraint(
            f"char_length(content) BETWEEN 1 AND {MAX_MESSAGE_CHARS}", name="chat_messages_content_length"
        ),
        CheckConstraint("seq >= 1", name="chat_messages_seq_valid"),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    role: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    # For an assistant message: the document passages it cited, as [{"n", "title", "page"}].
    sources: Mapped[list | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Document(Base):
    """An uploaded document that students' answers may draw on.

    scope "institute" is for everyone; scope "section" is for one section only. The uploader and
    subject names are copied in as text, like the attendance audit trail, so the overview keeps
    saying what was true at the time. A removed document keeps its row (who and when) but loses
    its file and its searchable text.
    """

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(_in("scope", DOCUMENT_SCOPES), name="documents_scope_valid"),
        CheckConstraint(
            "(scope = 'institute' AND section_id IS NULL AND subject_id IS NULL) "
            "OR (scope = 'section' AND section_id IS NOT NULL)",
            name="documents_scope_section_agree",
        ),
        CheckConstraint(_in("file_format", DOCUMENT_FORMATS), name="documents_format_valid"),
        CheckConstraint(_in("status", DOCUMENT_STATUSES), name="documents_status_valid"),
        CheckConstraint("char_length(title) BETWEEN 1 AND 200", name="documents_title_length"),
        CheckConstraint("char_length(file_name) BETWEEN 1 AND 255", name="documents_file_name_length"),
        CheckConstraint(f"file_size BETWEEN 0 AND {MAX_DOCUMENT_BYTES}", name="documents_size_valid"),
        CheckConstraint("chunk_count >= 0", name="documents_chunk_count_valid"),
        CheckConstraint(
            "(removed_at IS NULL) = (removed_reason IS NULL) "
            "AND (removed_reason IS NULL OR removed_reason IN ('removed', 'replaced'))",
            name="documents_removal_agrees",
        ),
        Index("documents_live_scope_idx", "scope", "section_id", postgresql_where=text("removed_at IS NULL")),
        Index("documents_created_at_idx", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(Text)
    section_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sections.id", ondelete="CASCADE"))
    section_label: Mapped[str | None] = mapped_column(Text)
    subject_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="SET NULL"))
    subject_label: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str] = mapped_column(Text)
    file_format: Mapped[str] = mapped_column(Text)
    file_size: Mapped[int] = mapped_column(Integer)
    content: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(Text, default="processing", server_default="processing")
    error: Mapped[str | None] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    uploader_name: Mapped[str] = mapped_column(Text)
    uploader_title: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    removed_by_name: Mapped[str | None] = mapped_column(Text)
    removed_reason: Mapped[str | None] = mapped_column(Text)


class Chunk(Base):
    """One searchable passage of a document, with its vector and a text-search column."""

    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal", name="chunks_position_key"),
        CheckConstraint("ordinal >= 0", name="chunks_ordinal_valid"),
        CheckConstraint("page IS NULL OR page >= 1", name="chunks_page_valid"),
        CheckConstraint("char_length(text) BETWEEN 1 AND 4000", name="chunks_text_length"),
        CheckConstraint("char_length(embedding_model) >= 1", name="chunks_model_valid"),
        Index("chunks_tsv_idx", "tsv", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("documents.id", ondelete="CASCADE"))
    ordinal: Mapped[int] = mapped_column(Integer)
    page: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_model: Mapped[str] = mapped_column(Text)
    tsv = mapped_column(TSVECTOR, Computed("to_tsvector('english', text)", persisted=True))


class SuggestedQuestion(Base):
    """A question a document can answer, with the answer written from that document.

    Made once when a document is read. The question is shown to students as something to ask, and
    a student's own question that is close enough to it gets the stored answer back without
    another call to the AI provider. The answer cites passages as [n]; sources says what each n is.
    Nothing here comes from or says anything about a student.
    """

    __tablename__ = "suggested_questions"
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal", name="suggested_questions_position_key"),
        CheckConstraint("ordinal >= 0", name="suggested_questions_ordinal_valid"),
        CheckConstraint("char_length(question) BETWEEN 1 AND 300", name="suggested_questions_question_length"),
        CheckConstraint("char_length(answer) BETWEEN 1 AND 2000", name="suggested_questions_answer_length"),
        CheckConstraint("char_length(embedding_model) >= 1", name="suggested_questions_model_valid"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("documents.id", ondelete="CASCADE"))
    ordinal: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    # What each [n] in the answer is, as [{"n", "title", "page"}], the same shape chat messages use.
    sources: Mapped[list] = mapped_column(JSONB)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_model: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UnansweredQuestion(Base):
    """A question the assistant could not answer, kept so staff can see what is missing.

    Deliberately anonymous: no user, no time of day, only the date. The section is kept only when
    it has enough students to hide in (see app.rag.unanswered); otherwise it is NULL and only an
    admin sees the question. The same question on the same day in the same place is one row with
    a count. Free text can still identify someone, and staff are told so where they read it.
    """

    __tablename__ = "unanswered_questions"
    __table_args__ = (
        CheckConstraint("char_length(question) BETWEEN 1 AND 2000", name="unanswered_question_length"),
        CheckConstraint("times_asked >= 1", name="unanswered_times_asked_valid"),
        Index(
            "unanswered_same_question_key",
            "asked_on",
            text("COALESCE(section_id, 0)"),
            text("md5(lower(btrim(regexp_replace(question, '\\s+', ' ', 'g'))))"),
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    asked_on: Mapped[date] = mapped_column(Date)
    section_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sections.id", ondelete="SET NULL"))
    question: Mapped[str] = mapped_column(Text)
    times_asked: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class StaffSignup(Base):
    """A request for a staff account, waiting for the admin. It is not a user: no one can sign in
    with it, and it becomes one only when the admin approves it (the row is then deleted)."""

    __tablename__ = "staff_signups"
    __table_args__ = (
        CheckConstraint("char_length(login_id) BETWEEN 1 AND 100", name="staff_signups_login_id_length"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 200", name="staff_signups_name_length"),
        CheckConstraint("char_length(title) BETWEEN 1 AND 60", name="staff_signups_title_length"),
        Index("staff_signups_login_id_lower_key", text("lower(login_id)"), unique=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    login_id: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text)  # chosen by the person; hashed like any password
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
