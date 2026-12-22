import pytest

from app.models import Assignment, Level, Section, Student, Subject
from tests.helpers import auth, make_user


@pytest.fixture
async def world(session):
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    a, b = Section(level_id=level.id, name="A"), Section(level_id=level.id, name="B")
    maths, physics, art = Subject(name="Maths", code="M1"), Subject(name="Physics"), Subject(name="Art")
    session.add_all([a, b, maths, physics, art])
    await session.commit()
    rao = await make_user(session, "t1", "staff", name="Dr Rao", title="Associate Professor")
    iyer = await make_user(session, "t2", "staff", name="Ms Iyer", title="Senior Teacher")
    gone = await make_user(session, "t3", "staff", name="Mr Gone", title="Teacher", active=False)
    pupil = await make_user(session, "s1", "student", name="Asha")
    session.add(Student(user_id=pupil.id, section_id=a.id))
    session.add_all(
        [
            Assignment(staff_id=rao.id, section_id=a.id, subject_id=maths.id),
            Assignment(staff_id=iyer.id, section_id=a.id, subject_id=maths.id),
            Assignment(staff_id=iyer.id, section_id=a.id, subject_id=physics.id),
            Assignment(staff_id=gone.id, section_id=a.id, subject_id=physics.id),
            Assignment(staff_id=rao.id, section_id=b.id, subject_id=art.id),  # another section
        ]
    )
    await session.commit()
    return {"pupil": pupil, "a": a}


async def test_student_sees_their_level_section_subjects_and_teachers(client, world):
    response = await client.get("/api/me/section", headers=auth(world["pupil"]))
    assert response.status_code == 200
    body = response.json()
    assert body["level"]["name"] == "Class 10" and body["section"]["name"] == "A"
    assert [s["name"] for s in body["subjects"]] == ["Maths", "Physics"]
    maths = body["subjects"][0]
    assert maths["code"] == "M1"
    assert [(t["name"], t["title"]) for t in maths["teachers"]] == [
        ("Dr Rao", "Associate Professor"),
        ("Ms Iyer", "Senior Teacher"),
    ]


async def test_inactive_teachers_and_other_sections_are_left_out(client, world):
    body = (await client.get("/api/me/section", headers=auth(world["pupil"]))).json()
    physics = next(s for s in body["subjects"] if s["name"] == "Physics")
    assert [t["name"] for t in physics["teachers"]] == ["Ms Iyer"]
    assert "Art" not in [s["name"] for s in body["subjects"]]


async def test_a_section_without_assignments_has_no_subjects(client, session):
    level = Level(name="Class 9")
    session.add(level)
    await session.commit()
    section = Section(level_id=level.id, name="A")
    session.add(section)
    pupil = await make_user(session, "s5", "student")
    await session.commit()
    session.add(Student(user_id=pupil.id, section_id=section.id))
    await session.commit()
    body = (await client.get("/api/me/section", headers=auth(pupil))).json()
    assert body["subjects"] == []


async def test_only_students_have_a_section(client, world, session):
    staff = await make_user(session, "t9", "staff")
    admin = await make_user(session, "admin1", "admin")
    assert (await client.get("/api/me/section", headers=auth(staff))).status_code == 403
    assert (await client.get("/api/me/section", headers=auth(admin))).status_code == 403
    assert (await client.get("/api/me/section")).status_code == 401


async def test_a_student_who_was_never_placed_gets_404(client, session):
    pupil = await make_user(session, "s7", "student")
    assert (await client.get("/api/me/section", headers=auth(pupil))).status_code == 404
