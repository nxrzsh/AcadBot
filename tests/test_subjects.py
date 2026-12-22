import pytest

from app.models import Assignment, Level, Section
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


async def create(client, user, name="Maths", code=None):
    body = {"name": name}
    if code is not None:
        body["code"] = code
    return await client.post("/api/subjects", json=body, headers=auth(user))


async def test_admin_creates_a_subject_with_optional_code(client, admin):
    plain = await create(client, admin, " Maths ")
    assert plain.status_code == 201
    assert plain.json()["name"] == "Maths" and plain.json()["code"] is None
    coded = await create(client, admin, "Physics", "PH101")
    assert coded.json()["code"] == "PH101"


async def test_only_admin_writes_and_students_cannot_read(client, staff, student):
    assert (await create(client, staff)).status_code == 403
    assert (await create(client, student)).status_code == 403
    assert (await client.get("/api/subjects", headers=auth(student))).status_code == 403
    assert (await client.get("/api/subjects", headers=auth(staff))).status_code == 200


async def test_duplicate_name_in_any_case_is_409(client, admin):
    await create(client, admin, "Maths")
    assert (await create(client, admin, "MATHS")).status_code == 409


@pytest.mark.parametrize(
    "name,code", [("", None), ("  ", None), ("x" * 101, None), ("Maths", ""), ("Maths", "c" * 21)]
)
async def test_bad_values_are_422(client, admin, name, code):
    assert (await create(client, admin, name, code)).status_code == 422


async def test_list_is_sorted_by_name(client, admin):
    for name in ("Physics", "Biology", "Chemistry"):
        await create(client, admin, name)
    names = [s["name"] for s in (await client.get("/api/subjects", headers=auth(admin))).json()]
    assert names == ["Biology", "Chemistry", "Physics"]


async def test_update_name_and_code_and_clear_the_code(client, admin):
    subject = (await create(client, admin, "Maths", "M1")).json()
    renamed = await client.patch(
        f"/api/subjects/{subject['id']}", json={"name": "Mathematics"}, headers=auth(admin)
    )
    assert renamed.json()["name"] == "Mathematics" and renamed.json()["code"] == "M1"
    cleared = await client.patch(f"/api/subjects/{subject['id']}", json={"code": None}, headers=auth(admin))
    assert cleared.json()["code"] is None and cleared.json()["name"] == "Mathematics"


async def test_name_cannot_be_set_to_null_and_clash_is_409(client, admin):
    maths = (await create(client, admin, "Maths")).json()
    await create(client, admin, "Physics")
    assert (
        await client.patch(f"/api/subjects/{maths['id']}", json={"name": None}, headers=auth(admin))
    ).status_code == 422
    assert (
        await client.patch(f"/api/subjects/{maths['id']}", json={"name": "physics"}, headers=auth(admin))
    ).status_code == 409


async def test_delete_unused_subject(client, admin):
    subject = (await create(client, admin)).json()
    assert (await client.delete(f"/api/subjects/{subject['id']}", headers=auth(admin))).status_code == 204


async def test_assigned_subject_cannot_be_deleted(client, admin, session):
    subject = (await create(client, admin)).json()
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    section = Section(level_id=level.id, name="A")
    session.add(section)
    teacher = await make_user(session, "t9", "staff")
    await session.commit()
    session.add(Assignment(staff_id=teacher.id, section_id=section.id, subject_id=subject["id"]))
    await session.commit()
    response = await client.delete(f"/api/subjects/{subject['id']}", headers=auth(admin))
    assert response.status_code == 409


async def test_unknown_subject_is_404(client, admin):
    assert (await client.patch("/api/subjects/999", json={"name": "x"}, headers=auth(admin))).status_code == 404
    assert (await client.delete("/api/subjects/999", headers=auth(admin))).status_code == 404


async def test_subject_with_attendance_records_cannot_be_deleted_and_says_why(client, admin, session):
    from datetime import date

    from app.models import Attendance

    subject = (await create(client, admin, "Chemistry")).json()
    pupil = await make_user(session, "s1", "student")
    session.add(
        Attendance(
            student_id=pupil.id,
            subject_id=subject["id"],
            classes_held=10,
            classes_attended=9,
            as_of_date=date(2026, 12, 22),
        )
    )
    await session.commit()
    response = await client.delete(f"/api/subjects/{subject['id']}", headers=auth(admin))
    assert response.status_code == 409
    assert "attendance" in response.json()["detail"].lower()
