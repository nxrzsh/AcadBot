import pytest
from sqlalchemy import select

from app.models import Level, Section, Student, User
from tests.helpers import auth, make_user


@pytest.fixture
async def admin(session):
    return await make_user(session, "admin1", "admin", title="Principal")


@pytest.fixture
async def school(session):
    """Class 10 A (S1 Asha, S2 Ravi), Class 10 B (S3 Meera), Class 9 A (S4 Kiran, inactive)."""
    ten, nine = Level(name="Class 10"), Level(name="Class 9")
    session.add_all([ten, nine])
    await session.commit()
    ten_a, ten_b = Section(level_id=ten.id, name="A"), Section(level_id=ten.id, name="B")
    nine_a = Section(level_id=nine.id, name="A")
    session.add_all([ten_a, ten_b, nine_a])
    await session.commit()
    sections = {"S1": ten_a, "S2": ten_a, "S3": ten_b, "S4": nine_a}
    names = {"S1": "Asha Rao", "S2": "Ravi", "S3": "Meera", "S4": "Kiran"}
    made = {}
    for login, section in sections.items():
        user = await make_user(session, login, "student", name=names[login], active=login != "S4")
        session.add(Student(user_id=user.id, section_id=section.id))
        made[login] = user
    await session.commit()
    return {"ten": ten, "nine": nine, "ten_a": ten_a, "ten_b": ten_b, "nine_a": nine_a, "users": made}


async def listing(client, admin, query=""):
    response = await client.get(f"/api/admin/students{query}", headers=auth(admin))
    assert response.status_code == 200
    return response.json()


async def test_list_shows_students_with_their_place(client, admin, school):
    body = await listing(client, admin)
    assert body["total"] == 4
    first = next(x for x in body["items"] if x["login_id"] == "S1")
    assert first["name"] == "Asha Rao" and first["level_name"] == "Class 10"
    assert first["section_name"] == "A" and first["is_active"] is True


async def test_filters_by_level_section_and_search(client, admin, school):
    by_level = await listing(client, admin, f"?level_id={school['ten'].id}")
    assert {x["login_id"] for x in by_level["items"]} == {"S1", "S2", "S3"}
    by_section = await listing(client, admin, f"?section_id={school['ten_b'].id}")
    assert [x["login_id"] for x in by_section["items"]] == ["S3"]
    by_name = await listing(client, admin, "?q=rao")
    assert [x["login_id"] for x in by_name["items"]] == ["S1"]
    by_id = await listing(client, admin, "?q=s4")
    assert [x["login_id"] for x in by_id["items"]] == ["S4"]


async def test_search_treats_percent_and_underscore_literally(client, admin, school):
    assert (await listing(client, admin, "?q=%25"))["total"] == 0
    assert (await listing(client, admin, "?q=_"))["total"] == 0


async def test_pagination(client, admin, school):
    page = await listing(client, admin, "?limit=2&offset=0")
    rest = await listing(client, admin, "?limit=2&offset=2")
    assert page["total"] == 4 and len(page["items"]) == 2 and len(rest["items"]) == 2
    assert {x["login_id"] for x in page["items"]}.isdisjoint({x["login_id"] for x in rest["items"]})


@pytest.mark.parametrize("query", ["?limit=0", "?limit=201", "?offset=-1"])
async def test_bad_paging_is_422(client, admin, school, query):
    assert (await client.get(f"/api/admin/students{query}", headers=auth(admin))).status_code == 422


async def test_staff_and_students_cannot_list_or_delete(client, school, session):
    staff = await make_user(session, "t1", "staff")
    pupil = school["users"]["S1"]
    for user in (staff, pupil):
        assert (await client.get("/api/admin/students", headers=auth(user))).status_code == 403
        deleted = await client.delete(f"/api/admin/students/{pupil.id}?confirm=S1", headers=auth(user))
        assert deleted.status_code == 403


async def test_delete_needs_the_students_id_typed_back(client, admin, school, session):
    pupil = school["users"]["S1"]
    for query in ("", "?confirm=", "?confirm=S2", "?confirm=Asha Rao"):
        response = await client.delete(f"/api/admin/students/{pupil.id}{query}", headers=auth(admin))
        assert response.status_code == 422, query
    assert await session.get(User, pupil.id) is not None


async def test_delete_removes_the_account_and_their_row_and_sessions(client, admin, school, session):
    pupil = school["users"]["S1"]
    response = await client.delete(f"/api/admin/students/{pupil.id}?confirm=s1", headers=auth(admin))
    assert response.status_code == 204
    assert (await session.execute(select(User).where(User.id == pupil.id))).first() is None
    assert (await session.execute(select(Student).where(Student.user_id == pupil.id))).first() is None
    assert (await client.get("/api/me", headers=auth(pupil))).status_code == 401
    assert (await listing(client, admin))["total"] == 3


async def test_only_students_can_be_deleted_here(client, admin, session):
    staff = await make_user(session, "t1", "staff")
    other_admin = await make_user(session, "admin2", "admin")
    for person in (staff, other_admin, admin):
        response = await client.delete(f"/api/admin/students/{person.id}?confirm={person.login_id}", headers=auth(admin))
        assert response.status_code == 404
    assert (await client.delete("/api/admin/students/99999?confirm=x", headers=auth(admin))).status_code == 404
