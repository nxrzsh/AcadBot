import pytest

from app.models import Level, Section, Subject
from tests.helpers import auth, make_user


@pytest.fixture
async def admin(session):
    return await make_user(session, "admin1", "admin", title="Principal")


@pytest.fixture
async def teacher(session):
    return await make_user(session, "t1", "staff", title="Associate Professor", name="Dr Rao")


@pytest.fixture
async def world(session):
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    a, b = Section(level_id=level.id, name="A"), Section(level_id=level.id, name="B")
    maths, physics = Subject(name="Maths"), Subject(name="Physics")
    session.add_all([a, b, maths, physics])
    await session.commit()
    return {"a": a, "b": b, "maths": maths, "physics": physics}


async def assign(client, admin, staff, section, subject):
    return await client.post(
        "/api/assignments",
        json={"staff_id": staff.id, "section_id": section.id, "subject_id": subject.id},
        headers=auth(admin),
    )


async def test_admin_assigns_and_the_answer_carries_names_and_title(client, admin, teacher, world):
    response = await assign(client, admin, teacher, world["a"], world["maths"])
    assert response.status_code == 201
    body = response.json()
    assert body["staff_name"] == "Dr Rao" and body["staff_title"] == "Associate Professor"
    assert body["level_name"] == "Class 10" and body["section_name"] == "A"
    assert body["subject_name"] == "Maths"


async def test_only_admin_can_assign_or_see_everything(client, admin, teacher, world, session):
    student = await make_user(session, "s1", "student")
    for user in (teacher, student):
        assert (await assign(client, user, teacher, world["a"], world["maths"])).status_code == 403
        assert (await client.get("/api/assignments", headers=auth(user))).status_code == 403


async def test_duplicate_assignment_is_409(client, admin, teacher, world):
    await assign(client, admin, teacher, world["a"], world["maths"])
    assert (await assign(client, admin, teacher, world["a"], world["maths"])).status_code == 409


async def test_same_teacher_may_teach_other_subjects_and_sections(client, admin, teacher, world):
    for section, subject in ((world["a"], world["maths"]), (world["a"], world["physics"]), (world["b"], world["maths"])):
        assert (await assign(client, admin, teacher, section, subject)).status_code == 201


async def test_only_active_staff_can_be_assigned(client, admin, world, session):
    student = await make_user(session, "s1", "student")
    other_admin = await make_user(session, "admin2", "admin")
    gone = await make_user(session, "t2", "staff", active=False)
    for person in (student, other_admin, gone):
        response = await assign(client, admin, person, world["a"], world["maths"])
        assert response.status_code == 422, person.login_id


async def test_unknown_staff_section_or_subject_is_404(client, admin, teacher, world):
    ghost = type("Ghost", (), {"id": 9999})()
    assert (await assign(client, admin, ghost, world["a"], world["maths"])).status_code == 404
    assert (
        await client.post(
            "/api/assignments",
            json={"staff_id": teacher.id, "section_id": 9999, "subject_id": world["maths"].id},
            headers=auth(admin),
        )
    ).status_code == 404
    assert (
        await client.post(
            "/api/assignments",
            json={"staff_id": teacher.id, "section_id": world["a"].id, "subject_id": 9999},
            headers=auth(admin),
        )
    ).status_code == 404


async def test_admin_lists_with_filters(client, admin, teacher, world, session):
    other = await make_user(session, "t2", "staff", title="Lecturer")
    await assign(client, admin, teacher, world["a"], world["maths"])
    await assign(client, admin, other, world["b"], world["physics"])
    everything = (await client.get("/api/assignments", headers=auth(admin))).json()
    assert len(everything) == 2
    by_staff = (await client.get(f"/api/assignments?staff_id={other.id}", headers=auth(admin))).json()
    assert [x["subject_name"] for x in by_staff] == ["Physics"]
    by_section = (await client.get(f"/api/assignments?section_id={world['a'].id}", headers=auth(admin))).json()
    assert [x["staff_name"] for x in by_section] == ["Dr Rao"]


async def test_staff_sees_only_their_own_assignments(client, admin, teacher, world, session):
    other = await make_user(session, "t2", "staff", title="Lecturer")
    await assign(client, admin, teacher, world["a"], world["maths"])
    await assign(client, admin, other, world["b"], world["physics"])
    mine = await client.get("/api/me/assignments", headers=auth(teacher))
    assert mine.status_code == 200
    assert [(x["section_name"], x["subject_name"]) for x in mine.json()] == [("A", "Maths")]


async def test_students_and_admins_have_no_me_assignments(client, admin, session):
    student = await make_user(session, "s1", "student")
    assert (await client.get("/api/me/assignments", headers=auth(student))).status_code == 403
    assert (await client.get("/api/me/assignments", headers=auth(admin))).status_code == 403


async def test_delete_assignment(client, admin, teacher, world):
    made = (await assign(client, admin, teacher, world["a"], world["maths"])).json()
    assert (await client.delete(f"/api/assignments/{made['id']}", headers=auth(admin))).status_code == 204
    assert (await client.get("/api/assignments", headers=auth(admin))).json() == []
    assert (await client.delete(f"/api/assignments/{made['id']}", headers=auth(admin))).status_code == 404
