import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Role, StaffSignup
from tests.helpers import auth, make_institute, make_user


@pytest.fixture
async def world(session):
    await make_institute(session, institute_type="university", term_label="semester")
    admin = await make_user(session, "admin1", Role.admin, title="Principal")
    staff = await make_user(session, "staff1", Role.staff, title="Lecturer")
    return admin, staff


# ---- the switch ---------------------------------------------------------------------------


async def test_staff_sign_up_is_off_until_the_admin_turns_it_on(client, world):
    admin, _ = world
    assert (await client.get("/api/institute")).json()["staff_signup_enabled"] is False
    assert (await client.get("/api/admin/institute", headers=auth(admin))).json()["staff_signup_enabled"] is False

    turned_on = await client.patch("/api/admin/institute", headers=auth(admin), json={"staff_signup_enabled": True})
    assert turned_on.json()["staff_signup_enabled"] is True
    assert (await client.get("/api/institute")).json()["staff_signup_enabled"] is True  # the sign-in page can see it

    await client.patch("/api/admin/institute", headers=auth(admin), json={"staff_signup_enabled": False})
    assert (await client.get("/api/institute")).json()["staff_signup_enabled"] is False


async def test_only_an_admin_can_switch_it(client, world):
    _, staff = world
    response = await client.patch("/api/admin/institute", headers=auth(staff), json={"staff_signup_enabled": True})
    assert response.status_code == 403


# ---- what is stored for a request ----------------------------------------------------------


def request_row(login_id="newteacher", **kw):
    return StaffSignup(**{**dict(login_id=login_id, name="New Teacher", title="Lecturer", password_hash="x"), **kw})


async def test_a_request_is_kept_apart_from_real_accounts(session, world):
    session.add(request_row())
    await session.commit()
    from sqlalchemy import func, select

    from app.models import User

    assert (await session.execute(select(func.count()).select_from(User).where(User.login_id == "newteacher"))).scalar_one() == 0


async def test_two_requests_cannot_ask_for_the_same_login_id_in_any_letter_case(session, world):
    session.add(request_row("Ms.Rao"))
    await session.commit()
    session.add(request_row("ms.RAO"))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


@pytest.mark.parametrize("field,value", [("login_id", ""), ("name", ""), ("title", ""), ("name", "n" * 201), ("title", "t" * 61)])
async def test_empty_or_oversized_fields_are_refused_by_the_database(session, world, field, value):
    session.add(request_row(**{field: value}))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()
