from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Attendance, AttendanceUpload, Level, Section, Subject, User
from tests.helpers import make_user

TODAY = date(2026, 12, 22)


async def expect_integrity_error(session, *objects):
    session.add_all(objects)
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


@pytest.fixture
async def base(session):
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    section = Section(level_id=level.id, name="A")
    subject = Subject(name="Maths")
    session.add_all([section, subject])
    await session.commit()
    pupil = await make_user(session, "s1", "student")
    teacher = await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")
    return {"section": section, "subject": subject, "pupil": pupil, "teacher": teacher}


def record(base, held=40, attended=30, **kw):
    return Attendance(
        student_id=base["pupil"].id,
        subject_id=base["subject"].id,
        classes_held=held,
        classes_attended=attended,
        as_of_date=TODAY,
        **kw,
    )


def upload(base, **kw):
    fields = dict(
        uploaded_by=base["teacher"].id,
        uploader_name="Dr Rao",
        uploader_title="Lecturer",
        section_id=base["section"].id,
        section_label="Class 10 / A",
        subject_id=base["subject"].id,
        subject_label="Maths",
        file_name="att.csv",
        file_format="csv",
        file_size=120,
        rows_accepted=1,
        rows_skipped=0,
        as_of_date=TODAY,
    )
    return AttendanceUpload(**{**fields, **kw})


async def test_a_valid_record_is_stored(session, base):
    session.add(record(base))
    await session.commit()
    row = (await session.execute(select(Attendance))).scalar_one()
    assert (row.classes_held, row.classes_attended) == (40, 30)


@pytest.mark.parametrize("held,attended", [(-1, 0), (10, 11), (5001, 5000), (10, -1)])
async def test_impossible_numbers_are_refused(session, base, held, attended):
    await expect_integrity_error(session, record(base, held, attended))


async def test_zero_held_zero_attended_is_allowed(session, base):
    session.add(record(base, 0, 0))
    await session.commit()


async def test_one_record_per_student_and_subject(session, base):
    session.add(record(base))
    await session.commit()
    await expect_integrity_error(session, record(base, 50, 40))


async def test_deleting_a_student_removes_their_attendance(session, base):
    session.add(record(base))
    await session.commit()
    await session.delete(await session.get(User, base["pupil"].id))
    await session.commit()
    assert (await session.execute(select(Attendance))).scalars().all() == []


async def test_a_subject_with_attendance_cannot_be_deleted(session, base):
    session.add(record(base))
    await session.commit()
    await session.delete(await session.get(Subject, base["subject"].id))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_audit_record_survives_deleted_uploader_section_and_subject(session, base):
    session.add(upload(base))
    await session.commit()
    await session.delete(await session.get(User, base["teacher"].id))
    await session.delete(await session.get(Section, base["section"].id))
    await session.delete(await session.get(Subject, base["subject"].id))
    await session.commit()
    kept = (await session.execute(select(AttendanceUpload))).scalar_one()
    assert kept.uploaded_by is None and kept.section_id is None and kept.subject_id is None
    assert (kept.uploader_name, kept.section_label, kept.subject_label) == ("Dr Rao", "Class 10 / A", "Maths")


async def test_deleting_an_upload_record_keeps_the_numbers(session, base):
    entry = upload(base)
    session.add(entry)
    await session.commit()
    session.add(record(base, upload_id=entry.id))
    await session.commit()
    await session.delete(entry)
    await session.commit()
    row = (await session.execute(select(Attendance))).scalar_one()
    assert row.upload_id is None


@pytest.mark.parametrize(
    "change", [{"file_format": "docx"}, {"rows_accepted": -1}, {"file_size": -1}, {"rows_skipped": -1}]
)
async def test_upload_record_checks(session, base, change):
    await expect_integrity_error(session, upload(base, **change))
