import asyncio
import hashlib

import pytest
from sqlalchemy import func, select

from app.models import Level, Section, Student, User
from tests.helpers import auth, make_user

HEADER = "student_id,name,level,section,password\n"
PREVIEW = "/api/admin/imports/preview"
CONFIRM = "/api/admin/imports/confirm"


@pytest.fixture
async def admin(session):
    return await make_user(session, "admin1", "admin", title="Principal")


async def upload(client, admin, text: str, digest: str | None = None, path=CONFIRM):
    data = text.encode()
    form = {} if path == PREVIEW else {"file_sha256": digest or hashlib.sha256(data).hexdigest()}
    return await client.post(
        path, files={"file": ("students.csv", data, "text/csv")}, data=form, headers=auth(admin)
    )


async def count(session, table):
    return (await session.execute(select(func.count()).select_from(table))).scalar_one()


async def login(client, login_id, password):
    return await client.post("/api/auth/login", json={"login_id": login_id, "password": password})


async def test_confirm_creates_students_levels_and_sections(client, admin, session):
    text = HEADER + "S1,Asha,Class 10,A,password1\nS2,Ravi,Class 10,B,password2\n"
    response = await upload(client, admin, text)
    assert response.status_code == 200
    assert response.json() == {"created": 2, "updated": 0, "levels_created": 1, "sections_created": 2}
    assert await count(session, Level) == 1 and await count(session, Section) == 2
    assert await count(session, Student) == 2


async def test_new_students_can_log_in_but_must_change_the_password(client, admin):
    await upload(client, admin, HEADER + "S1,Asha,Class 10,A,password1\n")
    login_response = await login(client, " s1 ", "password1")
    assert login_response.status_code == 200
    assert login_response.json()["must_change_password"] is True
    token = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
    blocked = await client.get("/api/me/assignments", headers=token)
    assert blocked.status_code == 403 and blocked.json()["detail"] == "must_change_password"


async def test_existing_student_is_moved_and_renamed_but_password_and_active_flag_stay(client, admin, session):
    await upload(client, admin, HEADER + "S1,Asha,Class 10,A,password1\n")
    student = (await session.execute(select(User).where(User.login_id == "S1"))).scalar_one()
    student.is_active = False
    await session.commit()

    response = await upload(client, admin, HEADER + "S1,Asha Rao,Class 11,Z,somethingelse\n")
    assert response.json()["updated"] == 1 and response.json()["created"] == 0

    await session.refresh(student)
    assert student.name == "Asha Rao" and student.is_active is False
    row = (await session.execute(select(Student).where(Student.user_id == student.id))).scalar_one()
    section = await session.get(Section, row.section_id)
    level = await session.get(Level, section.level_id)
    assert (level.name, section.name) == ("Class 11", "Z")
    assert (await login(client, "S1", "password1")).status_code == 401  # still inactive


async def test_existing_levels_and_sections_are_reused_ignoring_case(client, admin, session):
    await upload(client, admin, HEADER + "S1,Asha,Class 10,A,password1\n")
    response = await upload(client, admin, HEADER + "S2,Ravi,class 10,a,password2\n")
    assert response.json()["levels_created"] == 0 and response.json()["sections_created"] == 0
    assert await count(session, Level) == 1 and await count(session, Section) == 1


async def test_a_changed_file_is_refused(client, admin, session):
    text = HEADER + "S1,Asha,Class 10,A,password1\n"
    preview = await upload(client, admin, text, path=PREVIEW)
    digest = preview.json()["file_sha256"]
    edited = HEADER + "S1,Asha,Class 10,A,password1\nS2,Ravi,Class 10,A,password2\n"
    response = await upload(client, admin, edited, digest=digest)
    assert response.status_code == 409
    assert await count(session, User) == 1  # only the admin


async def test_the_digest_is_required(client, admin):
    response = await client.post(
        CONFIRM,
        files={"file": ("s.csv", (HEADER + "S1,A,C,A,password1\n").encode(), "text/csv")},
        headers=auth(admin),
    )
    assert response.status_code == 422


async def test_a_file_with_row_errors_is_refused_and_nothing_is_written(client, admin, session):
    text = HEADER + "S1,Asha,Class 10,A,password1\nS2,Ravi,Class 10,A,short\n"
    response = await upload(client, admin, text)
    assert response.status_code == 422
    assert "1 row" in response.json()["detail"]
    assert await count(session, User) == 1 and await count(session, Level) == 0


async def test_running_the_same_file_twice_is_harmless(client, admin, session):
    text = HEADER + "S1,Asha,Class 10,A,password1\n"
    await upload(client, admin, text)
    again = await upload(client, admin, text)
    assert again.json() == {"created": 0, "updated": 1, "levels_created": 0, "sections_created": 0}
    assert await count(session, Student) == 1


async def test_two_simultaneous_confirms_create_each_student_once(client, admin, session):
    text = HEADER + "".join(f"S{i},N{i},Class 10,A,password{i}\n" for i in range(12))
    first, second = await asyncio.gather(upload(client, admin, text), upload(client, admin, text))
    assert first.status_code == 200 and second.status_code == 200
    assert await count(session, Student) == 12
    assert await count(session, Level) == 1 and await count(session, Section) == 1
    created = first.json()["created"] + second.json()["created"]
    assert created == 12


async def test_a_failure_part_way_leaves_nothing_behind(client, admin, session, monkeypatch):
    import app.student_import as module

    real = module._new_user
    calls = {"n": 0}

    def explode_on_the_second(row, password_hash):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("boom")
        return real(row, password_hash)

    monkeypatch.setattr(module, "_new_user", explode_on_the_second)
    text = HEADER + "S1,Asha,Class 10,A,password1\nS2,Ravi,Class 10,A,password2\n"
    with pytest.raises(RuntimeError):
        await upload(client, admin, text)
    monkeypatch.undo()
    assert await count(session, User) == 1  # just the admin
    assert await count(session, Level) == 0 and await count(session, Section) == 0


async def test_only_admins_can_confirm(client, admin, session):
    staff = await make_user(session, "t1", "staff")
    assert (await upload(client, staff, HEADER + "S1,A,C,A,password1\n")).status_code == 403
