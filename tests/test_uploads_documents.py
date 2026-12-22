from datetime import date, datetime, timezone

import pytest

from app.models import AttendanceUpload, Level, Section, Subject, User
from app.rag.ingest import remove_document
from tests.helpers import auth, make_document, make_user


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
    for day, who, section, subject in ((1, rao, a, maths), (5, iyer, b, physics), (9, rao, a, physics)):
        session.add(
            AttendanceUpload(
                uploaded_by=who.id, uploader_name=who.name, uploader_title=who.title, section_id=section.id,
                section_label=f"Class 10 / {section.name}", subject_id=subject.id, subject_label=subject.name,
                file_name=f"att{day}.csv", file_format="csv", file_size=100, rows_accepted=30, rows_skipped=2,
                as_of_date=date(2026, 12, day), created_at=at(day),
            )
        )
    await session.commit()
    docs = {
        "wide": await make_document(session, iyer, b"Hostel rules text here.", "hostel.txt", title="Hostel rules", created_at=at(3)),
        "sec": await make_document(
            session, rao, b"Class A trip is on Friday.", "trip.txt", title="Class A trip", scope="section",
            section_id=a.id, section_label="Class 10 / A", subject_id=maths.id, subject_label="Maths", created_at=at(7),
        ),
        "old": await make_document(session, rao, b"Old notice about the library.", "old.txt", title="Old notice", created_at=at(11)),
    }
    return dict(admin=admin, rao=rao, iyer=iyer, a=a, b=b, maths=maths, physics=physics, docs=docs)


async def listing(client, user, query="", path="/api/admin/uploads"):
    response = await client.get(path + query, headers=auth(user))
    assert response.status_code == 200, response.text
    return response.json()


def names(body):
    return [i["file_name"] for i in body["items"]]


async def test_documents_and_attendance_share_one_list_newest_first(client, world):
    body = await listing(client, world["admin"])
    assert body["total"] == 6
    assert names(body) == ["old.txt", "att9.csv", "trip.txt", "att5.csv", "hostel.txt", "att1.csv"]
    assert [i["kind"] for i in body["items"]] == ["document", "attendance", "document", "attendance", "document", "attendance"]


async def test_a_document_row_says_what_it_is_and_where_it_applies(client, world):
    items = {i["file_name"]: i for i in (await listing(client, world["admin"]))["items"]}
    wide, sec = items["hostel.txt"], items["trip.txt"]
    assert (wide["title"], wide["scope"], wide["status"], wide["section_label"], wide["subject_label"]) == ("Hostel rules", "institute", "processing", "Whole institute", "")
    assert (sec["title"], sec["scope"], sec["section_label"], sec["subject_label"], sec["section_id"], sec["subject_id"]) == ("Class A trip", "section", "Class 10 / A", "Maths", world["a"].id, world["maths"].id)
    assert (sec["uploader_name"], sec["uploader_title"], sec["file_format"], sec["file_size"]) == ("Dr Rao", "Lecturer", "txt", len(b"Class A trip is on Friday."))
    assert (sec["rows_accepted"], sec["rows_skipped"], sec["as_of_date"]) == (None, None, None)
    assert (sec["removed_at"], sec["removed_by_name"], sec["removed_reason"]) == (None, None, None)
    att = items["att9.csv"]
    assert (att["rows_accepted"], att["title"], att["scope"], att["status"]) == (30, None, None, None)


async def test_the_kind_filter_picks_one_kind(client, world):
    assert names(await listing(client, world["admin"], "?kind=document")) == ["old.txt", "trip.txt", "hostel.txt"]
    assert names(await listing(client, world["admin"], "?kind=attendance")) == ["att9.csv", "att5.csv", "att1.csv"]


async def test_filters_apply_to_documents_too(client, world):
    admin = world["admin"]
    assert names(await listing(client, admin, f"?uploader_id={world['iyer'].id}")) == ["att5.csv", "hostel.txt"]
    assert names(await listing(client, admin, f"?section_id={world['a'].id}")) == ["att9.csv", "trip.txt", "att1.csv"]
    assert names(await listing(client, admin, f"?subject_id={world['maths'].id}")) == ["trip.txt", "att1.csv"]
    assert names(await listing(client, admin, "?since=2026-12-04&until=2026-12-08")) == ["trip.txt", "att5.csv"]


async def test_paging_works_across_both_kinds(client, world):
    admin = world["admin"]
    pages = [names(await listing(client, admin, f"?limit=4&offset={o}")) for o in (0, 4)]
    assert pages == [["old.txt", "att9.csv", "trip.txt", "att5.csv"], ["hostel.txt", "att1.csv"]]
    assert (await listing(client, admin, "?limit=4&offset=4"))["total"] == 6


async def test_removed_documents_stay_in_the_list_with_who_removed_them(client, world, session):
    await remove_document(session, world["docs"]["old"], by=world["admin"], reason="removed")
    await session.commit()
    old = next(i for i in (await listing(client, world["admin"]))["items"] if i["file_name"] == "old.txt")
    assert (old["removed_by_name"], old["removed_reason"]) == ("Head", "removed") and old["removed_at"] is not None


async def test_staff_see_only_their_own_documents_and_attendance(client, world):
    mine = await listing(client, world["rao"], path="/api/me/uploads")
    assert names(mine) == ["old.txt", "att9.csv", "trip.txt", "att1.csv"]
    assert names(await listing(client, world["iyer"], path="/api/me/uploads")) == ["att5.csv", "hostel.txt"]
    assert names(await listing(client, world["rao"], f"?uploader_id={world['iyer'].id}", path="/api/me/uploads")) == names(mine)


async def test_a_deleted_uploader_leaves_the_document_row_with_the_name(client, world, session):
    await session.delete(await session.get(User, world["iyer"].id))
    await session.commit()
    row = next(i for i in (await listing(client, world["admin"]))["items"] if i["file_name"] == "hostel.txt")
    assert row["uploader_id"] is None and row["uploader_name"] == "Ms Iyer"


async def test_a_document_row_carries_what_the_status_sentence_needs(client, world, session):
    ready = await make_document(
        session, world["rao"], b"Ready text here.", "ready.txt", title="Ready one", status="ready", page_count=3, chunk_count=7, created_at=at(12)
    )
    failed = await make_document(
        session, world["rao"], b"Failed text.", "failed.txt", title="Failed one", status="failed", error="This PDF is scanned.", created_at=at(13)
    )
    items = {i["file_name"]: i for i in (await listing(client, world["admin"]))["items"]}
    assert (items["ready.txt"]["page_count"], items["ready.txt"]["chunk_count"], items["ready.txt"]["error"]) == (3, 7, None)
    assert (items["failed.txt"]["status"], items["failed.txt"]["error"]) == ("failed", "This PDF is scanned.")
    assert (items["att9.csv"]["page_count"], items["att9.csv"]["chunk_count"], items["att9.csv"]["error"]) == (None, None, None)
