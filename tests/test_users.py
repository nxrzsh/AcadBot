import asyncio

import pytest
from sqlalchemy import func, select

from app.models import Role, User
from tests.helpers import auth, make_user


@pytest.fixture
async def admin(session):
    return await make_user(session, "admin1", Role.admin, title="Principal")


def new_user(**changes):
    body = {
        "login_id": "t1",
        "name": "Dr Rao",
        "title": "Assistant Professor",
        "role": "staff",
        "password": "temporary-pw-1",
    }
    return {**body, **changes}


async def create(client, admin, **changes):
    return await client.post("/api/admin/users", headers=auth(admin), json=new_user(**changes))


async def test_admin_creates_staff_with_title(client, admin):
    response = await create(client, admin)
    assert response.status_code == 201
    assert response.json() == {
        "id": response.json()["id"],
        "login_id": "t1",
        "name": "Dr Rao",
        "title": "Assistant Professor",
        "role": "staff",
        "is_active": True,
    }


async def test_created_user_must_change_password_at_first_login(client, admin):
    await create(client, admin)
    login = await client.post("/api/auth/login", json={"login_id": "t1", "password": "temporary-pw-1"})
    assert login.status_code == 200
    assert login.json()["must_change_password"] is True


async def test_admin_creates_admin_with_title_hod(client, admin):
    response = await create(client, admin, login_id="hod1", role="admin", title="Head of Department")
    assert response.status_code == 201
    assert response.json()["role"] == "admin"
    assert response.json()["title"] == "Head of Department"


async def test_staff_and_student_get_403_on_every_endpoint(client, session, admin):
    target = await make_user(session, "target", Role.staff, title="Lecturer")
    for user in (
        await make_user(session, "staff1", Role.staff, title="Lecturer"),
        await make_user(session, "stu1", Role.student),
    ):
        h = auth(user)
        assert (await client.post("/api/admin/users", headers=h, json=new_user())).status_code == 403
        assert (await client.get("/api/admin/users", headers=h)).status_code == 403
        assert (await client.patch(f"/api/admin/users/{target.id}", headers=h, json={"name": "x"})).status_code == 403
        reset = await client.post(
            f"/api/admin/users/{target.id}/reset-password", headers=h, json={"temporary_password": "another-pw-1"}
        )
        assert reset.status_code == 403


async def test_title_has_no_effect_on_permissions(client, session):
    principal = await make_user(session, "t9", Role.staff, title="Principal")
    assert (await client.get("/api/admin/users", headers=auth(principal))).status_code == 403


async def test_duplicate_login_id_409_case_and_space_insensitive(client, admin):
    assert (await create(client, admin, login_id="T1")).status_code == 201
    assert (await create(client, admin, login_id=" t1 ")).status_code == 409


async def test_login_id_stored_stripped(client, admin):
    assert (await create(client, admin, login_id="  t7  ")).json()["login_id"] == "t7"


@pytest.mark.parametrize(
    "bad",
    [
        {"title": ""},
        {"title": "x" * 61},
        {"title": None},
        {"role": "student"},
        {"role": "teacher"},
        {"password": "short"},
        {"password": "x" * 73},
        {"login_id": "   "},
        {"name": ""},
    ],
)
async def test_create_validation(client, admin, bad):
    assert (await create(client, admin, **bad)).status_code == 422


async def test_user_out_never_contains_hash(client, admin):
    await create(client, admin)
    for item in (await client.get("/api/admin/users", headers=auth(admin))).json():
        assert set(item) == {"id", "login_id", "name", "title", "role", "is_active"}


async def test_list_filters(client, session, admin):
    await make_user(session, "s1", Role.staff, title="Lecturer")
    await make_user(session, "s2", Role.staff, title="Lecturer", active=False)
    await make_user(session, "st1", Role.student)
    h = auth(admin)
    staff = (await client.get("/api/admin/users", headers=h, params={"role": "staff"})).json()
    assert {u["login_id"] for u in staff} == {"s1", "s2"}
    active_staff = (await client.get("/api/admin/users", headers=h, params={"role": "staff", "active": "true"})).json()
    assert {u["login_id"] for u in active_staff} == {"s1"}


async def test_patch_updates_name_title_role(client, session, admin):
    staff = await make_user(session, "s1", Role.staff, title="Lecturer")
    response = await client.patch(
        f"/api/admin/users/{staff.id}", headers=auth(admin), json={"title": "Dean", "name": "New Name", "role": "admin"}
    )
    assert response.status_code == 200
    assert (response.json()["title"], response.json()["name"], response.json()["role"]) == ("Dean", "New Name", "admin")


async def test_patch_unknown_user_404_and_student_role_untouchable(client, session, admin):
    student = await make_user(session, "st1", Role.student)
    h = auth(admin)
    assert (await client.patch("/api/admin/users/99999", headers=h, json={"name": "x"})).status_code == 404
    assert (await client.patch(f"/api/admin/users/{student.id}", headers=h, json={"role": "staff"})).status_code == 422


async def test_cannot_deactivate_last_active_admin(client, admin):
    response = await client.patch(f"/api/admin/users/{admin.id}", headers=auth(admin), json={"is_active": False})
    assert response.status_code == 409


async def test_cannot_demote_last_active_admin(client, admin):
    response = await client.patch(f"/api/admin/users/{admin.id}", headers=auth(admin), json={"role": "staff"})
    assert response.status_code == 409


async def test_inactive_admin_does_not_count_as_a_spare(client, session, admin):
    await make_user(session, "admin2", Role.admin, title="Dean", active=False)
    response = await client.patch(f"/api/admin/users/{admin.id}", headers=auth(admin), json={"is_active": False})
    assert response.status_code == 409


async def test_can_deactivate_admin_when_another_exists(client, session, admin):
    other = await make_user(session, "admin2", Role.admin, title="Dean")
    response = await client.patch(f"/api/admin/users/{other.id}", headers=auth(admin), json={"is_active": False})
    assert response.status_code == 200
    assert response.json()["is_active"] is False


async def test_two_admins_deactivating_each_other_leaves_one(client, session, admin):
    other = await make_user(session, "admin2", Role.admin, title="Dean")
    await asyncio.gather(
        client.patch(f"/api/admin/users/{other.id}", headers=auth(admin), json={"is_active": False}),
        client.patch(f"/api/admin/users/{admin.id}", headers=auth(other), json={"is_active": False}),
    )
    active = (
        await session.execute(
            select(func.count()).select_from(User).where(User.role == "admin", User.is_active.is_(True))
        )
    ).scalar_one()
    assert active == 1


async def test_deactivation_takes_effect_on_existing_token(client, session, admin):
    staff = await make_user(session, "s1", Role.staff, title="Lecturer")
    headers = auth(staff)
    assert (await client.get("/api/me", headers=headers)).status_code == 200
    await client.patch(f"/api/admin/users/{staff.id}", headers=auth(admin), json={"is_active": False})
    assert (await client.get("/api/me", headers=headers)).status_code == 401


async def test_reset_password_forces_change_and_old_password_fails(client, session, admin):
    staff = await make_user(session, "s1", Role.staff, title="Lecturer")
    response = await client.post(
        f"/api/admin/users/{staff.id}/reset-password", headers=auth(admin), json={"temporary_password": "temp-pass-99"}
    )
    assert response.status_code == 204
    old = await client.post("/api/auth/login", json={"login_id": "s1", "password": "password1"})
    assert old.status_code == 401
    new = await client.post("/api/auth/login", json={"login_id": "s1", "password": "temp-pass-99"})
    assert new.status_code == 200
    assert new.json()["must_change_password"] is True


async def test_reset_password_validation_and_unknown_user(client, session, admin):
    staff = await make_user(session, "s1", Role.staff, title="Lecturer")
    h = auth(admin)
    weak = await client.post(f"/api/admin/users/{staff.id}/reset-password", headers=h, json={"temporary_password": "short"})
    assert weak.status_code == 422
    missing = await client.post("/api/admin/users/99999/reset-password", headers=h, json={"temporary_password": "temp-pass-99"})
    assert missing.status_code == 404
