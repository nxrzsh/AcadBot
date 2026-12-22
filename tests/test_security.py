import httpx
import pytest
import pytest_asyncio
from fastapi import Depends, FastAPI
from sqlalchemy import update

from app.deps import current_user, current_user_allow_pending, require_roles
from app.models import Role, User
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password,
    verify_password,
)
from tests.helpers import auth, make_user


def test_hash_roundtrip():
    hashed = hash_password("password1")
    assert hashed != "password1"
    assert verify_password("password1", hashed)
    assert not verify_password("password2", hashed)


@pytest.mark.parametrize("bad", ["1234567", "é" * 37, "x" * 73, ""])
def test_validate_password_rejects(bad):
    with pytest.raises(ValueError):
        validate_password(bad)


@pytest.mark.parametrize("good", ["12345678", "é" * 36, "x" * 72])
def test_validate_password_accepts_8_to_72_bytes(good):
    validate_password(good)


def test_token_roundtrip_and_tamper():
    token = create_access_token(42)
    assert decode_access_token(token) == (42, 0)
    assert decode_access_token(create_access_token(42, 3)) == (42, 3)
    head, payload, sig = token.split(".")
    flipped = ("A" if sig[0] != "A" else "B") + sig[1:]
    assert decode_access_token(f"{head}.{payload}.{flipped}") is None
    assert decode_access_token("not-a-token") is None


def test_expired_token_returns_none():
    assert decode_access_token(create_access_token(1, expires_minutes=-1)) is None


@pytest_asyncio.fixture
async def probe(session):
    """A tiny app that exposes the dependencies under test."""
    app = FastAPI()

    @app.get("/any")
    async def any_user(user: User = Depends(current_user)):
        return {"id": user.id, "role": user.role}

    @app.get("/pending-ok")
    async def pending_ok(user: User = Depends(current_user_allow_pending)):
        return {"id": user.id}

    @app.get("/admin")
    async def admin_only(user: User = Depends(require_roles(Role.admin))):
        return {"id": user.id}

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://probe") as c:
        yield c


async def test_no_token_401(probe):
    assert (await probe.get("/any")).status_code == 401


async def test_deactivated_user_refused_immediately(probe, session):
    user = await make_user(session, "s1", Role.staff)
    headers = auth(user)
    assert (await probe.get("/any", headers=headers)).status_code == 200
    await session.execute(update(User).where(User.id == user.id).values(is_active=False))
    await session.commit()
    assert (await probe.get("/any", headers=headers)).status_code == 401


async def test_role_read_from_db_not_token(probe, session):
    user = await make_user(session, "s2", Role.staff)
    headers = auth(user)
    assert (await probe.get("/admin", headers=headers)).status_code == 403
    await session.execute(update(User).where(User.id == user.id).values(role="admin"))
    await session.commit()
    assert (await probe.get("/admin", headers=headers)).status_code == 200


async def test_must_change_password_blocked_except_pending_dep(probe, session):
    user = await make_user(session, "s3", Role.staff, must_change=True)
    blocked = await probe.get("/any", headers=auth(user))
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "must_change_password"
    assert (await probe.get("/pending-ok", headers=auth(user))).status_code == 200


async def test_wrong_role_403(probe, session):
    student = await make_user(session, "st1", Role.student)
    assert (await probe.get("/admin", headers=auth(student))).status_code == 403


async def test_token_for_deleted_user_401(probe, session):
    user = await make_user(session, "gone", Role.staff)
    headers = auth(user)
    await session.delete(user)
    await session.commit()
    assert (await probe.get("/any", headers=headers)).status_code == 401
