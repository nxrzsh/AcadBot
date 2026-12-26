from sqlalchemy import select

from app.models import Role, User
from tests.helpers import auth, make_user


async def login(client, login_id, password="password1"):
    return await client.post("/api/auth/login", json={"login_id": login_id, "password": password})


async def test_login_ok(client, session):
    await make_user(session, "T1", Role.staff)
    response = await login(client, "T1")
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["must_change_password"] is False


async def test_login_id_case_and_space_insensitive(client, session):
    await make_user(session, "1KS22CS001", Role.student)
    assert (await login(client, " 1ks22cs001 ")).status_code == 200


async def test_wrong_password_and_unknown_user_look_identical(client, session):
    await make_user(session, "T1", Role.staff)
    wrong = await login(client, "T1", "not-the-password")
    unknown = await login(client, "nobody")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_inactive_user_cannot_login(client, session):
    await make_user(session, "T1", Role.staff, active=False)
    assert (await login(client, "T1")).status_code == 401


async def test_throttle_429_with_retry_after(client, session):
    await make_user(session, "T1", Role.staff)
    for _ in range(5):
        assert (await login(client, "T1", "wrong-password")).status_code == 401
    blocked = await login(client, "T1", "wrong-password")
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    assert (await login(client, "T1")).status_code == 429  # even the right password waits


async def test_an_oversized_login_id_or_password_is_refused_before_the_throttle_sees_it(client, session):
    # The throttle keeps each failed login ID in memory, so a megabyte-long one must never get that far.
    await make_user(session, "T1", Role.staff)
    for _ in range(30):  # more than the 20 failures an IP is allowed
        assert (await login(client, "x" * 5000)).status_code == 422
        assert (await login(client, "T1", "p" * 5000)).status_code == 422
    assert (await login(client, "T1", "wrong-password")).status_code == 401  # not 429: nothing was counted
    assert (await login(client, "x" * 100)).status_code == 401  # the longest allowed ID is an ordinary unknown user


async def test_successful_logins_do_not_count(client, session):
    await make_user(session, "T1", Role.staff)
    for _ in range(8):
        assert (await login(client, "T1")).status_code == 200


async def test_change_password_flow(client, session):
    user = await make_user(session, "T1", Role.staff, must_change=True)
    response = await client.post(
        "/api/auth/change-password",
        headers=auth(user),
        json={"current_password": "password1", "new_password": "new-password-2"},
    )
    assert response.status_code == 204
    await session.refresh(user)
    assert user.must_change_password is False
    assert (await login(client, "T1", "password1")).status_code == 401
    assert (await login(client, "T1", "new-password-2")).status_code == 200


async def test_change_password_rejects_wrong_current(client, session):
    user = await make_user(session, "T1", Role.staff)
    response = await client.post(
        "/api/auth/change-password",
        headers=auth(user),
        json={"current_password": "nope-nope", "new_password": "new-password-2"},
    )
    assert response.status_code == 400


async def test_change_password_rejects_weak_new(client, session):
    user = await make_user(session, "T1", Role.staff)
    for bad in ("short", "x" * 73):
        response = await client.post(
            "/api/auth/change-password",
            headers=auth(user),
            json={"current_password": "password1", "new_password": bad},
        )
        assert response.status_code == 422


async def test_pending_user_can_only_change_password(client, session):
    user = await make_user(session, "T1", Role.staff, must_change=True)
    blocked = await client.get("/api/me", headers=auth(user))
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "must_change_password"


async def test_me_returns_title(client, session):
    user = await make_user(session, "T1", Role.staff, title="Associate Professor", name="Dr Rao")
    body = (await client.get("/api/me", headers=auth(user))).json()
    assert body == {
        "id": user.id,
        "login_id": "T1",
        "name": "Dr Rao",
        "title": "Associate Professor",
        "role": "staff",
        "must_change_password": False,
    }


async def test_html_in_title_is_stored_as_plain_text(client, session):
    user = await make_user(session, "T1", Role.staff, title="<b>x</b>")
    assert (await client.get("/api/me", headers=auth(user))).json()["title"] == "<b>x</b>"


async def bearer(client, login_id, password):
    token = (await login(client, login_id, password)).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_password_change_invalidates_tokens_issued_before_it(client, session):
    await make_user(session, "T1", Role.staff)
    old = await bearer(client, "T1", "password1")
    assert (await client.get("/api/me", headers=old)).status_code == 200
    changed = await client.post(
        "/api/auth/change-password", headers=old,
        json={"current_password": "password1", "new_password": "new-password-2"},
    )
    assert changed.status_code == 204
    assert (await client.get("/api/me", headers=old)).status_code == 401
    fresh = await bearer(client, "T1", "new-password-2")
    assert (await client.get("/api/me", headers=fresh)).status_code == 200


async def test_admin_reset_invalidates_the_users_existing_tokens(client, session):
    admin = await make_user(session, "admin1", Role.admin, title="Principal")
    staff = await make_user(session, "T1", Role.staff, title="Lecturer")
    stolen = await bearer(client, "T1", "password1")
    assert (await client.get("/api/me", headers=stolen)).status_code == 200
    reset = await client.post(
        f"/api/admin/users/{staff.id}/reset-password", headers=auth(admin),
        json={"temporary_password": "temp-pass-99"},
    )
    assert reset.status_code == 204
    assert (await client.get("/api/me", headers=stolen)).status_code == 401
    assert (await client.get("/api/me", headers=auth(admin))).status_code == 200  # others unaffected
