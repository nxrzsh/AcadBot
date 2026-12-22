from datetime import date, datetime, timezone

import pytest

from app.models import AttendanceUpload, Level, Section, Subject, User
from tests.helpers import auth, make_user


def at(day: int) -> datetime:
    return datetime(2026, 12, day, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
async def world(session):
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    a, b = Section(level_id=level.id, name="A"), Section(level_id=level.id, name="B")
    maths, physics = Subject(name="Maths"), Subject(name="Physics")
    session.add_all([a, b, maths, physics])
    admin = await make_user(session, "admin1", "admin", name="Head", title="Principal")
    rao = await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")
    iyer = await make_user(session, "t2", "staff", name="Ms Iyer", title="Senior Teacher")
    await session.commit()

    def entry(who, section, subject, day, name, label_s, label_j, size=100):
        return AttendanceUpload(
            uploaded_by=who.id, uploader_name=who.name, uploader_title=who.title,
            section_id=section.id, section_label=label_s, subject_id=subject.id, subject_label=label_j,
            file_name=name, file_format="csv", file_size=size, rows_accepted=30, rows_skipped=2,
            as_of_date=date(2026, 12, day), created_at=at(day),
        )

    session.add_all(
        [
            entry(rao, a, maths, 1, "first.csv", "Class 10 / A", "Maths"),
            entry(iyer, b, physics, 5, "second.csv", "Class 10 / B", "Physics"),
            entry(rao, a, physics, 9, "third.csv", "Class 10 / A", "Physics"),
        ]
    )
    await session.commit()
    return {"admin": admin, "rao": rao, "iyer": iyer, "a": a, "b": b, "maths": maths, "physics": physics}


async def listing(client, user, query="", path="/api/admin/uploads"):
    response = await client.get(path + query, headers=auth(user))
    assert response.status_code == 200, response.text
    return response.json()


def names(body):
    return [item["file_name"] for item in body["items"]]


async def test_admin_sees_every_upload_newest_first_with_who_what_and_where(client, world):
    body = await listing(client, world["admin"])
    assert body["total"] == 3 and names(body) == ["third.csv", "second.csv", "first.csv"]
    item = body["items"][0]
    assert item["kind"] == "attendance"
    assert (item["uploader_name"], item["uploader_title"]) == ("Dr Rao", "Lecturer")
    assert (item["section_label"], item["subject_label"]) == ("Class 10 / A", "Physics")
    assert (item["file_format"], item["file_size"], item["rows_accepted"], item["rows_skipped"]) == ("csv", 100, 30, 2)
    assert item["as_of_date"] == "2026-12-09" and item["created_at"].startswith("2026-12-09")


async def test_filters(client, world):
    admin = world["admin"]
    assert names(await listing(client, admin, f"?uploader_id={world['iyer'].id}")) == ["second.csv"]
    assert names(await listing(client, admin, f"?section_id={world['a'].id}")) == ["third.csv", "first.csv"]
    assert names(await listing(client, admin, f"?subject_id={world['physics'].id}")) == ["third.csv", "second.csv"]
    assert names(await listing(client, admin, "?since=2026-12-05")) == ["third.csv", "second.csv"]
    assert names(await listing(client, admin, "?until=2026-12-05")) == ["second.csv", "first.csv"]
    assert names(await listing(client, admin, "?since=2026-12-05&until=2026-12-05")) == ["second.csv"]
    both = await listing(client, admin, f"?uploader_id={world['rao'].id}&subject_id={world['physics'].id}")
    assert names(both) == ["third.csv"]


async def test_document_kind_is_accepted_and_empty_when_there_are_no_documents(client, world):
    assert (await listing(client, world["admin"], "?kind=document"))["total"] == 0
    assert (await listing(client, world["admin"], "?kind=attendance"))["total"] == 3
    assert (await client.get("/api/admin/uploads?kind=video", headers=auth(world["admin"]))).status_code == 422


async def test_paging(client, world):
    first = await listing(client, world["admin"], "?limit=2")
    rest = await listing(client, world["admin"], "?limit=2&offset=2")
    assert first["total"] == 3 and names(first) == ["third.csv", "second.csv"] and names(rest) == ["first.csv"]
    for bad in ("?limit=0", "?limit=201", "?offset=-1"):
        assert (await client.get("/api/admin/uploads" + bad, headers=auth(world["admin"]))).status_code == 422


async def test_staff_and_students_cannot_use_the_admin_list(client, world, session):
    pupil = await make_user(session, "s1", "student")
    for user in (world["rao"], pupil):
        assert (await client.get("/api/admin/uploads", headers=auth(user))).status_code == 403
    assert (await client.get("/api/admin/uploads")).status_code == 401


async def test_staff_see_only_their_own_uploads(client, world):
    mine = await listing(client, world["rao"], path="/api/me/uploads")
    assert mine["total"] == 2 and names(mine) == ["third.csv", "first.csv"]
    theirs = await listing(client, world["iyer"], path="/api/me/uploads")
    assert names(theirs) == ["second.csv"]


async def test_me_uploads_ignores_an_attempt_to_ask_for_someone_else(client, world):
    body = await listing(client, world["rao"], f"?uploader_id={world['iyer'].id}", path="/api/me/uploads")
    assert names(body) == ["third.csv", "first.csv"]


async def test_students_have_no_uploads_list(client, session):
    pupil = await make_user(session, "s1", "student")
    assert (await client.get("/api/me/uploads", headers=auth(pupil))).status_code == 403


async def test_history_survives_a_deleted_account_and_section(client, world, session):
    await session.delete(await session.get(User, world["rao"].id))
    await session.delete(await session.get(Section, world["b"].id))
    await session.commit()
    body = await listing(client, world["admin"])
    assert body["total"] == 3
    deleted = next(i for i in body["items"] if i["file_name"] == "first.csv")
    assert deleted["uploader_id"] is None and deleted["uploader_name"] == "Dr Rao"
    assert names(await listing(client, world["admin"], "?uploader_id=999999")) == []
