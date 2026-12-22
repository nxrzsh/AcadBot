import asyncio
import copy

from sqlalchemy import func, select

from app.config import settings
from app.models import Institute, User

TOKEN = {"X-Setup-Token": settings.SETUP_TOKEN}

PAYLOAD = {
    "institute_name": "Test University",
    "institute_type": "university",
    "attendance_threshold": 75,
    "admin": {
        "login_id": "admin1",
        "name": "A. Admin",
        "title": "Principal",
        "password": "long-enough-pw",
    },
}


def payload(**changes):
    body = copy.deepcopy(PAYLOAD)
    body.update(changes)
    return body


async def counts(session):
    institutes = (await session.execute(select(func.count()).select_from(Institute))).scalar_one()
    users = (await session.execute(select(func.count()).select_from(User))).scalar_one()
    return institutes, users


async def test_status_false_then_true(client):
    assert (await client.get("/api/setup/status")).json() == {"configured": False}
    assert (await client.post("/api/setup", json=payload(), headers=TOKEN)).status_code == 201
    assert (await client.get("/api/setup/status")).json() == {"configured": True}


async def test_wrong_or_missing_token_403_and_nothing_created(client, session):
    for headers in ({}, {"X-Setup-Token": "wrong-token-value-123"}):
        response = await client.post("/api/setup", json=payload(), headers=headers)
        assert response.status_code == 403
    assert await counts(session) == (0, 0)


async def test_setup_creates_institute_and_admin_with_title(client, session):
    response = await client.post("/api/setup", json=payload(), headers=TOKEN)
    assert response.status_code == 201
    token = response.json()["access_token"]
    me = await client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["role"] == "admin"
    assert me.json()["title"] == "Principal"
    institute = await session.get(Institute, 1)
    assert institute.name == "Test University"
    assert institute.institute_type == "university"
    assert institute.term_label == "semester"  # default for a university
    assert institute.staff_can_upload_institute_docs is True


async def test_setup_closed_forever(client, session):
    assert (await client.post("/api/setup", json=payload(), headers=TOKEN)).status_code == 201
    again = await client.post("/api/setup", json=payload(), headers=TOKEN)
    assert again.status_code == 409
    assert await counts(session) == (1, 1)


async def test_concurrent_setups_one_wins(client, session):
    other = payload()
    other["admin"]["login_id"] = "admin2"
    results = await asyncio.gather(
        client.post("/api/setup", json=payload(), headers=TOKEN),
        client.post("/api/setup", json=other, headers=TOKEN),
    )
    assert sorted(r.status_code for r in results) == [201, 409]
    assert await counts(session) == (1, 1)


async def test_term_label_rules(client, session):
    school = await client.post(
        "/api/setup", json=payload(institute_type="school"), headers=TOKEN
    )
    assert school.status_code == 201
    assert (await session.get(Institute, 1)).term_label == "class"


async def test_institute_type_needs_an_explicit_term_label(client, session):
    response = await client.post(
        "/api/setup", json=payload(institute_type="institute"), headers=TOKEN
    )
    assert response.status_code == 422
    assert await counts(session) == (0, 0)
    ok = await client.post(
        "/api/setup", json=payload(institute_type="institute", term_label="batch"), headers=TOKEN
    )
    assert ok.status_code == 201


async def test_threshold_bounds(client, session):
    for bad in (-1, 101):
        response = await client.post(
            "/api/setup", json=payload(attendance_threshold=bad), headers=TOKEN
        )
        assert response.status_code == 422
    assert await counts(session) == (0, 0)


async def test_invalid_admin_creates_nothing(client, session):
    for admin_changes in (
        {"password": "short"},
        {"password": "x" * 73},
        {"title": "x" * 61},
        {"login_id": "   "},
    ):
        body = payload()
        body["admin"].update(admin_changes)
        response = await client.post("/api/setup", json=body, headers=TOKEN)
        assert response.status_code == 422, admin_changes
    assert await counts(session) == (0, 0)


async def test_admin_login_id_is_stored_stripped(client, session):
    body = payload()
    body["admin"]["login_id"] = "  admin1  "
    assert (await client.post("/api/setup", json=body, headers=TOKEN)).status_code == 201
    admin = (await session.execute(select(User))).scalar_one()
    assert admin.login_id == "admin1"
    assert admin.must_change_password is False
