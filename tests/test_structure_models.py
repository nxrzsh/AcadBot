import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Assignment, Level, Section, Student, Subject, User
from tests.helpers import make_user


async def expect_integrity_error(session, *objects):
    session.add_all(objects)
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def make_level(session, name="Class 10"):
    level = Level(name=name)
    session.add(level)
    await session.commit()
    return level


async def make_section(session, level, name="A"):
    section = Section(level_id=level.id, name=name)
    session.add(section)
    await session.commit()
    return section


async def test_level_name_unique_ignoring_case(session):
    await make_level(session, "Class 10")
    await expect_integrity_error(session, Level(name="class 10"))


async def test_level_name_length_checked(session):
    await expect_integrity_error(session, Level(name=""))
    await expect_integrity_error(session, Level(name="x" * 101))


async def test_section_name_unique_per_level_only(session):
    ten = await make_level(session, "Class 10")
    nine = await make_level(session, "Class 9")
    await make_section(session, ten, "A")
    await make_section(session, nine, "A")  # same name in another level is fine
    await expect_integrity_error(session, Section(level_id=ten.id, name="a"))


async def test_subject_name_unique_ignoring_case(session):
    session.add(Subject(name="Maths"))
    await session.commit()
    await expect_integrity_error(session, Subject(name="MATHS"))


async def test_deleting_a_user_removes_their_student_row(session):
    section = await make_section(session, await make_level(session))
    user = await make_user(session, "s1", "student")
    session.add(Student(user_id=user.id, section_id=section.id))
    await session.commit()

    await session.delete(user)
    await session.commit()
    assert (await session.execute(select(Student))).scalars().all() == []


async def test_section_with_students_cannot_be_deleted(session):
    section = await make_section(session, await make_level(session))
    user = await make_user(session, "s1", "student")
    session.add(Student(user_id=user.id, section_id=section.id))
    await session.commit()

    await session.delete(section)
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_level_with_sections_cannot_be_deleted(session):
    level = await make_level(session)
    await make_section(session, level)
    await session.delete(level)
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_assignment_is_unique_per_staff_section_subject(session):
    section = await make_section(session, await make_level(session))
    subject = Subject(name="Maths")
    session.add(subject)
    staff = await make_user(session, "t1", "staff")
    await session.commit()

    session.add(Assignment(staff_id=staff.id, section_id=section.id, subject_id=subject.id))
    await session.commit()
    await expect_integrity_error(
        session, Assignment(staff_id=staff.id, section_id=section.id, subject_id=subject.id)
    )


async def test_deleting_a_staff_member_removes_their_assignments(session):
    section = await make_section(session, await make_level(session))
    subject = Subject(name="Maths")
    session.add(subject)
    staff = await make_user(session, "t1", "staff")
    await session.commit()
    session.add(Assignment(staff_id=staff.id, section_id=section.id, subject_id=subject.id))
    await session.commit()

    await session.delete(await session.get(User, staff.id))
    await session.commit()
    assert (await session.execute(select(Assignment))).scalars().all() == []
