from datetime import date

import pytest

from app.models import Assignment, Attendance, Level, Section, Student, Subject
from tests.helpers import auth, make_institute, make_user

DAY = date(2026, 12, 1)


@pytest.fixture
async def world(session):
    await make_institute(session, attendance_threshold=75)
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    section = Section(level_id=level.id, name="A")
    maths, physics, art = Subject(name="Maths", code="M1"), Subject(name="Physics"), Subject(name="Art")
    session.add_all([section, maths, physics, art])
    await session.commit()
    pupil = await make_user(session, "s1", "student")
    friend = await make_user(session, "s2", "student")
    teacher = await make_user(session, "t1", "staff")
    for who in (pupil, friend):
        session.add(Student(user_id=who.id, section_id=section.id))
    for subject in (maths, physics, art):
        session.add(Assignment(staff_id=teacher.id, section_id=section.id, subject_id=subject.id))
    session.add_all(
        [
            Attendance(student_id=pupil.id, subject_id=maths.id, classes_held=40, classes_attended=32, as_of_date=DAY),
            Attendance(student_id=pupil.id, subject_id=physics.id, classes_held=40, classes_attended=28, as_of_date=DAY),
            Attendance(student_id=friend.id, subject_id=maths.id, classes_held=40, classes_attended=1, as_of_date=DAY),
        ]
    )
    await session.commit()
    return {"pupil": pupil, "friend": friend, "maths": maths, "physics": physics, "art": art}


async def fetch(client, user):
    response = await client.get("/api/me/attendance", headers=auth(user))
    assert response.status_code == 200
    return response.json()


def by_name(body):
    return {s["subject_name"]: s for s in body["subjects"]}


async def test_each_subject_has_numbers_and_computed_answers(client, world):
    body = await fetch(client, world["pupil"])
    assert body["threshold"] == 75
    maths = by_name(body)["Maths"]
    assert (maths["classes_held"], maths["classes_attended"], maths["percentage"]) == (40, 32, 80.0)
    assert (maths["meets_threshold"], maths["classes_can_miss"], maths["classes_needed"]) == (True, 2, 0)
    assert maths["as_of_date"] == "2026-12-01" and maths["subject_code"] == "M1"
    physics = by_name(body)["Physics"]
    assert (physics["percentage"], physics["meets_threshold"]) == (70.0, False)
    assert (physics["classes_can_miss"], physics["classes_needed"]) == (0, 8)


async def test_overall_adds_up_every_subject_with_data(client, world):
    overall = (await fetch(client, world["pupil"]))["overall"]
    assert (overall["classes_held"], overall["classes_attended"], overall["percentage"]) == (80, 60, 75.0)
    assert overall["meets_threshold"] is True and overall["classes_can_miss"] == 0


async def test_a_subject_without_data_is_listed_with_empty_numbers(client, world):
    art = by_name(await fetch(client, world["pupil"]))["Art"]
    assert art["has_data"] is False
    assert art["classes_held"] is None and art["percentage"] is None and art["classes_can_miss"] is None


async def test_the_institutes_threshold_is_used(client, world, session):
    from app.models import Institute

    (await session.get(Institute, 1)).attendance_threshold = 60
    await session.commit()
    body = await fetch(client, world["pupil"])
    assert body["threshold"] == 60
    assert by_name(body)["Physics"]["meets_threshold"] is True  # 70% is fine at 60


async def test_a_student_sees_only_their_own_numbers(client, world):
    mine = by_name(await fetch(client, world["pupil"]))["Maths"]
    friends = by_name(await fetch(client, world["friend"]))["Maths"]
    assert mine["classes_attended"] == 32 and friends["classes_attended"] == 1


async def test_no_data_at_all_gives_no_overall(client, session):
    await make_institute(session)
    level = Level(name="Class 9")
    session.add(level)
    await session.commit()
    section = Section(level_id=level.id, name="A")
    session.add(section)
    pupil = await make_user(session, "s5", "student")
    await session.commit()
    session.add(Student(user_id=pupil.id, section_id=section.id))
    await session.commit()
    body = await fetch(client, pupil)
    assert body["overall"] is None and body["subjects"] == []


async def test_only_students_have_attendance_here(client, world, session):
    staff = await make_user(session, "t9", "staff")
    assert (await client.get("/api/me/attendance", headers=auth(staff))).status_code == 403
    assert (await client.get("/api/me/attendance")).status_code == 401
