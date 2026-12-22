import pytest

from app.models import Assignment, Level, Student, Subject
from tests.helpers import auth, make_user


@pytest.fixture
async def admin(session):
    return await make_user(session, "admin1", "admin", title="Principal")


@pytest.fixture
async def staff(session):
    return await make_user(session, "t1", "staff", title="Teacher")


@pytest.fixture
async def student(session):
    return await make_user(session, "s1", "student")


@pytest.fixture
async def level(session):
    row = Level(name="Class 10")
    session.add(row)
    await session.commit()
    return row


async def create(client, user, level_id, name="A"):
    return await client.post(
        "/api/sections", json={"level_id": level_id, "name": name}, headers=auth(user)
    )


async def test_admin_creates_a_section(client, admin, level):
    response = await create(client, admin, level.id, "  A ")
    assert response.status_code == 201
    assert response.json() == {
        "id": response.json()["id"],
        "level_id": level.id,
        "level_name": "Class 10",
        "name": "A",
        "student_count": 0,
    }


async def test_only_admin_can_write_and_students_cannot_read(client, staff, student, level):
    assert (await create(client, staff, level.id)).status_code == 403
    assert (await create(client, student, level.id)).status_code == 403
    assert (await client.get("/api/sections", headers=auth(student))).status_code == 403
    assert (await client.get("/api/sections", headers=auth(staff))).status_code == 200


async def test_unknown_level_is_404(client, admin):
    assert (await create(client, admin, 999)).status_code == 404


async def test_same_name_in_two_levels_but_not_twice_in_one(client, admin, level, session):
    other = Level(name="Class 9")
    session.add(other)
    await session.commit()
    assert (await create(client, admin, level.id, "A")).status_code == 201
    assert (await create(client, admin, other.id, "A")).status_code == 201
    assert (await create(client, admin, level.id, "a")).status_code == 409


@pytest.mark.parametrize("name", ["", "  ", "x" * 101])
async def test_bad_names_are_422(client, admin, level, name):
    assert (await create(client, admin, level.id, name)).status_code == 422


async def test_list_filters_by_level_and_sorts(client, admin, level, session):
    other = Level(name="Class 9")
    session.add(other)
    await session.commit()
    for name in ("B", "A"):
        await create(client, admin, level.id, name)
    await create(client, admin, other.id, "Z")
    everything = (await client.get("/api/sections", headers=auth(admin))).json()
    assert len(everything) == 3
    only = (await client.get(f"/api/sections?level_id={level.id}", headers=auth(admin))).json()
    assert [s["name"] for s in only] == ["A", "B"]


async def test_rename_checks_clash_inside_the_level(client, admin, level):
    a = (await create(client, admin, level.id, "A")).json()
    await create(client, admin, level.id, "B")
    ok = await client.patch(f"/api/sections/{a['id']}", json={"name": "C"}, headers=auth(admin))
    assert ok.status_code == 200 and ok.json()["name"] == "C"
    clash = await client.patch(f"/api/sections/{a['id']}", json={"name": "b"}, headers=auth(admin))
    assert clash.status_code == 409


async def test_delete_empty_section(client, admin, level):
    section = (await create(client, admin, level.id)).json()
    assert (await client.delete(f"/api/sections/{section['id']}", headers=auth(admin))).status_code == 204


async def test_section_with_students_cannot_be_deleted_and_counts_them(client, admin, level, session):
    section = (await create(client, admin, level.id)).json()
    pupil = await make_user(session, "s9", "student")
    session.add(Student(user_id=pupil.id, section_id=section["id"]))
    await session.commit()
    response = await client.delete(f"/api/sections/{section['id']}", headers=auth(admin))
    assert response.status_code == 409
    listed = (await client.get("/api/sections", headers=auth(admin))).json()
    assert listed[0]["student_count"] == 1


async def test_section_with_assignments_cannot_be_deleted(client, admin, level, session):
    section = (await create(client, admin, level.id)).json()
    teacher = await make_user(session, "t9", "staff")
    subject = Subject(name="Maths")
    session.add(subject)
    await session.commit()
    session.add(Assignment(staff_id=teacher.id, section_id=section["id"], subject_id=subject.id))
    await session.commit()
    response = await client.delete(f"/api/sections/{section['id']}", headers=auth(admin))
    assert response.status_code == 409


async def test_unknown_section_is_404(client, admin):
    assert (await client.patch("/api/sections/999", json={"name": "x"}, headers=auth(admin))).status_code == 404
    assert (await client.delete("/api/sections/999", headers=auth(admin))).status_code == 404
