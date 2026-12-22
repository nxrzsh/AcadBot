import pytest
from sqlalchemy.exc import IntegrityError

from app.models import AISettings, Institute, User


def institute(**kw):
    base = dict(id=1, name="Test Institute", institute_type="school", term_label="class")
    return Institute(**{**base, **kw})


def user(login_id="a1", **kw):
    base = dict(login_id=login_id, name="N", role="staff", password_hash="x")
    return User(**{**base, **kw})


async def commit_expecting_integrity_error(session, *objects):
    session.add_all(objects)
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_second_institute_row_rejected(session):
    session.add(institute())
    await session.commit()
    await commit_expecting_integrity_error(session, institute(id=2))


async def test_duplicate_login_id_case_insensitive(session):
    session.add(user("A1"))
    await session.commit()
    await commit_expecting_integrity_error(session, user("a1"))


async def test_invalid_role_rejected(session):
    await commit_expecting_integrity_error(session, user(role="teacher"))


async def test_invalid_institute_type_rejected(session):
    await commit_expecting_integrity_error(session, institute(institute_type="college"))


async def test_ai_settings_single_row(session):
    session.add(AISettings(id=1, provider="groq", model="m"))
    await session.commit()
    await commit_expecting_integrity_error(session, AISettings(id=2, provider="groq", model="m"))


async def test_logo_type_must_be_allowed_or_null(session):
    await commit_expecting_integrity_error(
        session, institute(logo_bytes=b"<svg/>", logo_type="image/svg+xml")
    )
    session.add(institute(logo_bytes=b"x", logo_type="image/png"))
    await session.commit()


async def test_title_length_bounds(session):
    await commit_expecting_integrity_error(session, user(title="x" * 61))
    await commit_expecting_integrity_error(session, user(title=""))


async def test_threshold_bounds(session):
    await commit_expecting_integrity_error(session, institute(attendance_threshold=101))
