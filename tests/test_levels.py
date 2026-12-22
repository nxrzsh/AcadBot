import pytest

from app.models import Section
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


async def create(client, user, name="Class 10"):
    return await client.post("/api/levels", json={"name": name}, headers=auth(user))


async def test_admin_creates_a_level_and_the_name_is_trimmed(client, admin):
    response = await create(client, admin, "  Class 10  ")
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Class 10"
    assert body["section_count"] == 0


async def test_only_admin_can_write(client, staff, student):
    assert (await create(client, staff)).status_code == 403
    assert (await create(client, student)).status_code == 403
    assert (await client.post("/api/levels", json={"name": "x"})).status_code == 401


async def test_staff_can_list_but_students_cannot(client, admin, staff, student):
    await create(client, admin, "Class 9")
    listed = await client.get("/api/levels", headers=auth(staff))
    assert listed.status_code == 200
    assert [x["name"] for x in listed.json()] == ["Class 9"]
    assert (await client.get("/api/levels", headers=auth(student))).status_code == 403


async def test_list_is_sorted_naturally_by_name(client, admin):
    for name in ("Semester 10", "Semester 2", "Semester 1"):
        await create(client, admin, name)
    names = [x["name"] for x in (await client.get("/api/levels", headers=auth(admin))).json()]
    assert names == ["Semester 1", "Semester 2", "Semester 10"]


async def test_duplicate_name_in_any_case_is_409(client, admin):
    await create(client, admin, "Class 10")
    response = await create(client, admin, "class 10")
    assert response.status_code == 409


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
async def test_bad_names_are_422(client, admin, name):
    assert (await create(client, admin, name)).status_code == 422


async def test_rename_and_rename_clash(client, admin):
    first = (await create(client, admin, "Class 9")).json()
    await create(client, admin, "Class 10")
    renamed = await client.patch(f"/api/levels/{first['id']}", json={"name": "Grade 9"}, headers=auth(admin))
    assert renamed.status_code == 200 and renamed.json()["name"] == "Grade 9"
    clash = await client.patch(f"/api/levels/{first['id']}", json={"name": "class 10"}, headers=auth(admin))
    assert clash.status_code == 409


async def test_renaming_a_level_to_its_own_name_in_other_case_is_allowed(client, admin):
    level = (await create(client, admin, "class 9")).json()
    response = await client.patch(f"/api/levels/{level['id']}", json={"name": "Class 9"}, headers=auth(admin))
    assert response.status_code == 200 and response.json()["name"] == "Class 9"


async def test_delete_empty_level(client, admin):
    level = (await create(client, admin)).json()
    assert (await client.delete(f"/api/levels/{level['id']}", headers=auth(admin))).status_code == 204
    assert (await client.get("/api/levels", headers=auth(admin))).json() == []


async def test_level_with_sections_cannot_be_deleted(client, admin, session):
    level = (await create(client, admin)).json()
    session.add(Section(level_id=level["id"], name="A"))
    await session.commit()
    response = await client.delete(f"/api/levels/{level['id']}", headers=auth(admin))
    assert response.status_code == 409
    assert "section" in response.json()["detail"].lower()
    listed = (await client.get("/api/levels", headers=auth(admin))).json()
    assert listed[0]["section_count"] == 1


async def test_unknown_level_is_404(client, admin):
    assert (await client.patch("/api/levels/999", json={"name": "x"}, headers=auth(admin))).status_code == 404
    assert (await client.delete("/api/levels/999", headers=auth(admin))).status_code == 404
