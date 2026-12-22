import hashlib

import pytest
from sqlalchemy import func, select

from app.models import Level, Section, Student, User
from tests.helpers import auth, make_user

HEADER = "student_id,name,level,section,password\n"
PREVIEW = "/api/admin/imports/preview"


@pytest.fixture
async def admin(session):
    return await make_user(session, "admin1", "admin", title="Principal")


@pytest.fixture
async def existing(session):
    """Class 10 / A with one student, S1, whose password must never be touched by an import."""
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    section = Section(level_id=level.id, name="A")
    session.add(section)
    await session.commit()
    pupil = await make_user(session, "S1", "student", name="Old Name")
    session.add(Student(user_id=pupil.id, section_id=section.id))
    await session.commit()
    return pupil


async def preview(client, admin, csv_text: str | bytes):
    data = csv_text.encode() if isinstance(csv_text, str) else csv_text
    return await client.post(
        PREVIEW, files={"file": ("students.csv", data, "text/csv")}, headers=auth(admin)
    )


async def counts(session):
    result = []
    for table in (User, Level, Section, Student):
        result.append((await session.execute(select(func.count()).select_from(table))).scalar_one())
    return tuple(result)


async def test_counts_creates_updates_and_new_structure(client, admin, existing):
    text = (
        HEADER
        + "S1,New Name,Class 10,A,ignored\n"
        + "S2,Ravi,Class 10,A,password2\n"
        + "S3,Meera,Class 11,B,password3\n"
        + "S4,Kiran,Class 11,B,password4\n"
        + "S5,Zoya,Class 10,C,password5\n"
    )
    response = await preview(client, admin, text)
    assert response.status_code == 200
    body = response.json()
    assert body["to_create"] == 4 and body["to_update"] == 1
    assert body["levels_to_create"] == 1  # Class 11, once, however many rows use it
    assert body["sections_to_create"] == 2  # Class 11/B and Class 10/C
    assert body["total_rows"] == 5 and body["error_count"] == 0 and body["errors"] == []
    assert body["file_sha256"] == hashlib.sha256(text.encode()).hexdigest()


async def test_levels_and_sections_match_existing_names_ignoring_case(client, admin, existing):
    body = (await preview(client, admin, HEADER + "S2,Ravi,class 10,a,password2\n")).json()
    assert body["levels_to_create"] == 0 and body["sections_to_create"] == 0


async def test_preview_writes_nothing(client, admin, existing, session):
    before = await counts(session)
    await preview(client, admin, HEADER + "S2,Ravi,Class 12,Z,password2\nS1,Changed,Class 10,A,x\n")
    assert await counts(session) == before
    refreshed = await session.get(User, existing.id, populate_existing=True)
    assert refreshed.name == "Old Name"


async def test_staff_and_admin_login_ids_are_never_updated(client, admin, existing, session):
    await make_user(session, "T1", "staff")
    body = (await preview(client, admin, HEADER + "t1,Hijack,Class 10,A,password2\nadmin1,X,Class 10,A,password3\n")).json()
    assert body["to_create"] == 0 and body["to_update"] == 0
    assert body["error_count"] == 2
    assert all("staff or admin" in e["message"] for e in body["errors"])


async def test_password_rules_apply_to_new_students_only(client, admin, existing):
    text = (
        HEADER
        + "S1,Old Name,Class 10,A,\n"  # existing: blank password is fine
        + "S2,Ravi,Class 10,A,short\n"
        + "S3,Meera,Class 10,A,\n"
        + f"S4,Kiran,Class 10,A,{'p' * 73}\n"
        + "S5,Zoya,Class 10,A,longenough\n"
    )
    body = (await preview(client, admin, text)).json()
    assert body["to_update"] == 1 and body["to_create"] == 1
    assert [e["row"] for e in body["errors"]] == [3, 4, 5]
    assert "password" in body["errors"][0]["message"].lower()


async def test_row_errors_from_the_parser_are_reported_with_row_numbers(client, admin):
    body = (await preview(client, admin, HEADER + "S1,,Class 10,A,password1\nS2,Ok,Class 10,A,password2\n")).json()
    assert body["errors"][0]["row"] == 2 and "name" in body["errors"][0]["message"]
    assert body["to_create"] == 1


async def test_only_the_first_200_errors_are_listed_but_all_are_counted(client, admin):
    rows = "".join(f"S{i},N,Class 10,A,short\n" for i in range(250))
    body = (await preview(client, admin, HEADER + rows)).json()
    assert body["error_count"] == 250 and len(body["errors"]) == 200


async def test_wrong_headers_give_422_listing_the_columns_found(client, admin):
    response = await preview(client, admin, "id,name\nS1,Asha\n")
    assert response.status_code == 422
    assert "student_id" in response.json()["detail"] and "id, name" in response.json()["detail"]


async def test_non_utf8_and_empty_files_are_422(client, admin):
    assert (await preview(client, admin, HEADER.encode() + "S1,Ásha,C,A,pw123456\n".encode("latin-1"))).status_code == 422
    assert (await preview(client, admin, "")).status_code == 422


async def test_more_than_5000_rows_is_422(client, admin):
    rows = "".join(f"S{i},N,C,A,password1\n" for i in range(5001))
    assert (await preview(client, admin, HEADER + rows)).status_code == 422


async def test_file_over_2_mb_is_413(client, admin):
    big = HEADER + "S1,Asha,C,A," + "p" * (2 * 1024 * 1024)
    assert (await preview(client, admin, big)).status_code == 413


async def test_only_admins_can_import_and_a_file_is_required(client, admin, session):
    staff = await make_user(session, "t1", "staff")
    student = await make_user(session, "s9", "student")
    for user in (staff, student):
        assert (await preview(client, user, HEADER + "S2,R,C,A,password1\n")).status_code == 403
    no_auth = await client.post(PREVIEW, files={"file": ("s.csv", b"x", "text/csv")})
    assert no_auth.status_code == 401
    assert (await client.post(PREVIEW, headers=auth(admin))).status_code == 422
