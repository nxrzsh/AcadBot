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


# ---- the admin's waiting list ---------------------------------------------------------------


async def waiting(client, user):
    return await client.get("/api/admin/staff-signups", headers=auth(user))


async def test_the_list_shows_who_is_waiting_oldest_first_and_never_the_password(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    await ask(client, login_id="first", name="First Person")
    await ask(client, login_id="second", name="Second Person")
    response = await waiting(client, admin)
    assert response.status_code == 200
    rows = response.json()
    assert [r["login_id"] for r in rows] == ["first", "second"]
    assert set(rows[0]) == {"id", "login_id", "name", "title", "created_at"}
    assert "Chosen-pass-1" not in response.text and "$2" not in response.text


@pytest.mark.parametrize("who", ["staff", "nobody"])
async def test_only_an_admin_can_see_or_decide_requests(client, session, world, who):
    admin, staff = world
    await open_sign_up(client, admin)
    await ask(client)
    [row] = await pending(session)
    headers = auth(staff) if who == "staff" else {}
    expected = 403 if who == "staff" else 401
    assert (await client.get("/api/admin/staff-signups", headers=headers)).status_code == expected
    assert (await client.post(f"/api/admin/staff-signups/{row.id}/approve", headers=headers)).status_code == expected
    assert (await client.delete(f"/api/admin/staff-signups/{row.id}", headers=headers)).status_code == expected
    assert len(await pending(session)) == 1


async def test_approving_makes_a_teaching_account_with_the_password_they_chose(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    await ask(client)
    [row] = await pending(session)
    response = await client.post(f"/api/admin/staff-signups/{row.id}/approve", headers=auth(admin))
    assert response.status_code == 201
    body = response.json()
    assert (body["login_id"], body["name"], body["title"], body["role"], body["is_active"]) == (
        "newteacher", "New Teacher", "Lecturer", "staff", True,
    )
    assert await pending(session) == []  # the request is gone
    # They sign in with the password they chose, and are not forced to change it again.
    signed_in = await client.post("/api/auth/login", json={"login_id": "NewTeacher", "password": WANTS["password"]})
    assert signed_in.status_code == 200
    assert signed_in.json()["must_change_password"] is False
    token = signed_in.json()["access_token"]
    me = (await client.get("/api/me", headers={"Authorization": f"Bearer {token}"})).json()
    assert me["role"] == "staff"


async def test_an_approved_teacher_has_no_sections_until_the_admin_assigns_them(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    await ask(client)
    [row] = await pending(session)
    await client.post(f"/api/admin/staff-signups/{row.id}/approve", headers=auth(admin))
    token = (await client.post("/api/auth/login", json={"login_id": "newteacher", "password": WANTS["password"]})).json()["access_token"]
    mine = await client.get("/api/me/assignments", headers={"Authorization": f"Bearer {token}"})
    assert mine.status_code == 200 and mine.json() == []


async def test_declining_removes_the_request_and_nobody_can_sign_in(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    await ask(client)
    [row] = await pending(session)
    assert (await client.delete(f"/api/admin/staff-signups/{row.id}", headers=auth(admin))).status_code == 204
    assert await pending(session) == []
    signed_in = await client.post("/api/auth/login", json={"login_id": "newteacher", "password": WANTS["password"]})
    assert signed_in.status_code == 401
    # The same login ID can be asked for again afterwards.
    assert (await ask(client)).status_code == 202


async def test_deciding_on_a_request_that_does_not_exist_is_404(client, session, world):
    admin, _ = world
    assert (await client.post("/api/admin/staff-signups/999/approve", headers=auth(admin))).status_code == 404
    assert (await client.delete("/api/admin/staff-signups/999", headers=auth(admin))).status_code == 404


async def test_approving_twice_does_not_make_two_accounts(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    await ask(client)
    [row] = await pending(session)
    assert (await client.post(f"/api/admin/staff-signups/{row.id}/approve", headers=auth(admin))).status_code == 201
    assert (await client.post(f"/api/admin/staff-signups/{row.id}/approve", headers=auth(admin))).status_code == 404


async def test_if_the_admin_made_that_login_in_the_meantime_approval_is_refused_and_the_request_kept(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    await ask(client)
    [row] = await pending(session)
    await make_user(session, "NEWTEACHER", Role.staff)  # the admin added them by hand
    response = await client.post(f"/api/admin/staff-signups/{row.id}/approve", headers=auth(admin))
    assert response.status_code == 409
    assert len(await pending(session)) == 1  # still there to decline


async def test_requests_can_still_be_decided_after_sign_up_is_switched_off(client, session, world):
    admin, _ = world
    await open_sign_up(client, admin)
    await ask(client)
    await client.patch("/api/admin/institute", headers=auth(admin), json={"staff_signup_enabled": False})
    [row] = await pending(session)
    assert (await waiting(client, admin)).json()[0]["login_id"] == "newteacher"
    assert (await client.post(f"/api/admin/staff-signups/{row.id}/approve", headers=auth(admin))).status_code == 201


async def test_two_admins_approving_at_the_same_moment_make_one_account(client, session, world):
    import asyncio

    from sqlalchemy import func, select

    from app.models import User

    admin, _ = world
    await open_sign_up(client, admin)
    await ask(client)
    [row] = await pending(session)
    results = await asyncio.gather(
        *[client.post(f"/api/admin/staff-signups/{row.id}/approve", headers=auth(admin)) for _ in range(2)]
    )
    assert sorted(r.status_code for r in results) == [201, 404]
    count = (await session.execute(select(func.count()).select_from(User).where(User.login_id == "newteacher"))).scalar_one()
    assert count == 1
