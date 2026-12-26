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


# ---- asking for an account -----------------------------------------------------------------

WANTS = {"login_id": "newteacher", "name": "New Teacher", "title": "Lecturer", "password": "Chosen-pass-1"}


async def open_sign_up(client, admin):
    await client.patch("/api/admin/institute", headers=auth(admin), json={"staff_signup_enabled": True})


def ask(client, **changes):
    return client.post("/api/staff-signup", json={**WANTS, **changes})


async def pending(session):
    from sqlalchemy import select

    return list((await session.execute(select(StaffSignup))).scalars())


async def test_nobody_can_ask_while_sign_up_is_closed(client, session, world):
    response = await ask(client)
    assert response.status_code == 403
    assert await pending(session) == []


async def test_a_request_is_kept_for_the_admin_and_gives_no_access(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    response = await ask(client)
    assert response.status_code == 202
    [row] = await pending(session)
    assert (row.login_id, row.name, row.title) == ("newteacher", "New Teacher", "Lecturer")
    assert row.password_hash != WANTS["password"] and row.password_hash.startswith("$2")  # hashed, never plain
    # Until the admin approves, there is no account to sign in to.
    signed_in = await client.post("/api/auth/login", json={"login_id": "newteacher", "password": WANTS["password"]})
    assert signed_in.status_code == 401


@pytest.mark.parametrize("taken", ["staff1", "STAFF1", " Staff1 "])
async def test_a_login_id_that_belongs_to_an_account_is_refused_in_any_letter_case(client, session, world, taken):
    admin, _ = world
    await open_sign_up(client, admin)
    response = await ask(client, login_id=taken)
    assert response.status_code == 409
    assert "login ID" in response.json()["detail"]
    assert await pending(session) == []


async def test_a_login_id_already_asked_for_is_refused(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    assert (await ask(client)).status_code == 202
    assert (await ask(client, login_id="NEWTEACHER", name="Someone Else")).status_code == 409
    assert len(await pending(session)) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"password": "short"},
        {"password": "p" * 300},
        {"login_id": ""},
        {"login_id": "x" * 101},
        {"name": ""},
        {"name": "n" * 201},
        {"title": ""},
        {"title": "t" * 61},
        {"title": None},
    ],
)
async def test_a_request_with_a_bad_field_is_refused(client, session, world, changes):
    admin, _ = world
    await open_sign_up(client, admin)
    assert (await ask(client, **changes)).status_code == 422
    assert await pending(session) == []


async def test_markup_in_a_name_is_kept_as_plain_text(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    assert (await ask(client, name="<img src=x onerror=alert(1)>")).status_code == 202
    assert (await pending(session))[0].name == "<img src=x onerror=alert(1)>"


async def test_one_address_can_only_ask_a_few_times_an_hour(client, session, world, monkeypatch):
    from app.config import settings
    from app.main import app, make_signup_throttle

    admin, _ = world
    await open_sign_up(client, admin)
    monkeypatch.setattr(settings, "STAFF_SIGNUP_MAX_PER_IP_PER_HOUR", 3)
    app.state.signup_throttle = make_signup_throttle()
    for n in range(3):
        assert (await ask(client, login_id=f"t{n}")).status_code == 202
    blocked = await ask(client, login_id="t9")
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    assert len(await pending(session)) == 3


async def test_refused_requests_count_against_the_limit_too(client, session, world, monkeypatch):
    # Otherwise guessing which login IDs exist (a 409 each time) would be free.
    from app.config import settings
    from app.main import app, make_signup_throttle

    admin, _ = world
    await open_sign_up(client, admin)
    monkeypatch.setattr(settings, "STAFF_SIGNUP_MAX_PER_IP_PER_HOUR", 3)
    app.state.signup_throttle = make_signup_throttle()
    for _ in range(3):
        assert (await ask(client, login_id="staff1")).status_code == 409
    assert (await ask(client, login_id="staff1")).status_code == 429


async def test_the_list_waiting_for_the_admin_has_a_ceiling(client, session, world, monkeypatch):
    from app.config import settings

    admin, _ = world
    await open_sign_up(client, admin)
    monkeypatch.setattr(settings, "STAFF_SIGNUP_MAX_PENDING", 2)
    assert (await ask(client, login_id="a1")).status_code == 202
    assert (await ask(client, login_id="a2")).status_code == 202
    full = await ask(client, login_id="a3")
    assert full.status_code == 429
    assert "waiting" in full.json()["detail"]
    assert len(await pending(session)) == 2
