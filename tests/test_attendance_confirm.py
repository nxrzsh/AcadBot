import hashlib
import io
from datetime import date, timedelta

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.models import Assignment, Attendance, AttendanceUpload, Level, Section, Student, Subject
from tests.helpers import auth, make_user

CONFIRM = "/api/attendance/confirm"
HEADER = "student_id,classes_held,classes_attended\n"


@pytest.fixture
async def school(session):
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    a, b = Section(level_id=level.id, name="A"), Section(level_id=level.id, name="B")
    maths, physics = Subject(name="Maths"), Subject(name="Physics")
    session.add_all([a, b, maths, physics])
    await session.commit()
    pupils = {}
    for login, section in (("S1", a), ("S2", a), ("S3", b)):
        pupils[login] = await make_user(session, login, "student")
        session.add(Student(user_id=pupils[login].id, section_id=section.id))
    teacher = await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")
    session.add_all(
        [
            Assignment(staff_id=teacher.id, section_id=a.id, subject_id=maths.id),
            Assignment(staff_id=teacher.id, section_id=a.id, subject_id=physics.id),
        ]
    )
    await session.commit()
    return {"a": a, "b": b, "maths": maths, "physics": physics, "pupils": pupils, "teacher": teacher}


async def confirm(client, user, school, text=HEADER + "S1,40,32\nS2,40,40\n", subject="maths", digest=None, name="att.csv", **form):
    data = text if isinstance(text, bytes) else text.encode()
    fields = {
        "section_id": str(school["a"].id),
        "subject_id": str(school[subject].id),
        "file_sha256": digest or hashlib.sha256(data).hexdigest(),
        **form,
    }
    return await client.post(CONFIRM, files={"file": (name, data, "text/csv")}, data=fields, headers=auth(user))


async def rows(session, subject):
    result = await session.execute(
        select(Attendance).where(Attendance.subject_id == subject.id).order_by(Attendance.student_id)
    )
    return [(r.classes_held, r.classes_attended) for r in result.scalars()]


async def total(session, table):
    return (await session.execute(select(func.count()).select_from(table))).scalar_one()


async def test_confirm_saves_the_rows_and_writes_an_audit_record(client, school, session):
    response = await confirm(client, school["teacher"], school, as_of="2026-12-01")
    assert response.status_code == 200
    body = response.json()
    assert (body["saved"], body["skipped"], body["replaced"]) == (2, 0, 0)
    assert await rows(session, school["maths"]) == [(40, 32), (40, 40)]

    audit = (await session.execute(select(AttendanceUpload))).scalar_one()
    assert audit.id == body["upload_id"]
    assert (audit.uploader_name, audit.uploader_title) == ("Dr Rao", "Lecturer")
    assert (audit.section_label, audit.subject_label) == ("Class 10 / A", "Maths")
    assert (audit.file_name, audit.file_format, audit.rows_accepted, audit.rows_skipped) == ("att.csv", "csv", 2, 0)
    assert audit.as_of_date == date(2026, 12, 1) and audit.file_size > 0
    saved = (await session.execute(select(Attendance))).scalars().first()
    assert saved.upload_id == audit.id and saved.as_of_date == date(2026, 12, 1)


async def test_skipped_rows_are_not_saved_but_are_counted(client, school, session):
    text = HEADER + "S1,40,32\nS3,40,30\nGHOST,40,30\n"
    body = (await confirm(client, school["teacher"], school, text)).json()
    assert (body["saved"], body["skipped"]) == (1, 2)
    assert await total(session, Attendance) == 1


async def test_a_new_upload_replaces_the_old_numbers_for_the_same_subject_only(client, school, session):
    await confirm(client, school["teacher"], school, as_of=(date.today() - timedelta(days=30)).isoformat())
    await confirm(client, school["teacher"], school, subject="physics", text=HEADER + "S1,10,5\n")
    again = await confirm(client, school["teacher"], school, HEADER + "S1,50,45\n")
    assert again.json()["replaced"] == 1
    assert await rows(session, school["maths"]) == [(50, 45), (40, 40)]
    assert await rows(session, school["physics"]) == [(10, 5)]
    assert await total(session, AttendanceUpload) == 3
    s1_maths = (
        await session.execute(
            select(Attendance).where(
                Attendance.student_id == school["pupils"]["S1"].id, Attendance.subject_id == school["maths"].id
            )
        )
    ).scalar_one()
    assert s1_maths.upload_id == again.json()["upload_id"] and s1_maths.as_of_date == date.today()


async def test_a_changed_file_is_refused_and_nothing_is_saved(client, school, session):
    original = HEADER + "S1,40,32\n"
    digest = hashlib.sha256(original.encode()).hexdigest()
    response = await confirm(client, school["teacher"], school, HEADER + "S1,40,40\n", digest=digest)
    assert response.status_code == 409
    assert await total(session, Attendance) == 0 and await total(session, AttendanceUpload) == 0


async def test_the_digest_is_required(client, school):
    response = await client.post(
        CONFIRM,
        files={"file": ("a.csv", (HEADER + "S1,1,1\n").encode(), "text/csv")},
        data={"section_id": str(school["a"].id), "subject_id": str(school["maths"].id)},
        headers=auth(school["teacher"]),
    )
    assert response.status_code == 422


async def test_a_file_with_no_valid_rows_saves_nothing(client, school, session):
    response = await confirm(client, school["teacher"], school, HEADER + "S3,40,30\n")
    assert response.status_code == 422 and "no valid rows" in response.json()["detail"].lower()
    assert await total(session, AttendanceUpload) == 0


async def test_only_assigned_staff_and_admins_can_confirm(client, school, session):
    other = await make_user(session, "t2", "staff")
    assert (await confirm(client, other, school)).status_code == 403
    assert (await confirm(client, school["pupils"]["S1"], school)).status_code == 403
    admin = await make_user(session, "admin1", "admin", name="Head", title="Principal")
    assert (await confirm(client, admin, school)).status_code == 200
    assert await total(session, Attendance) == 2


async def test_a_student_who_changed_section_after_the_preview_is_skipped(client, school, session):
    text = HEADER + "S1,40,32\nS2,40,40\n"
    digest = hashlib.sha256(text.encode()).hexdigest()
    moved = await session.get(Student, school["pupils"]["S2"].id)
    moved.section_id = school["b"].id
    await session.commit()
    body = (await confirm(client, school["teacher"], school, text, digest=digest)).json()
    assert (body["saved"], body["skipped"]) == (1, 1)


async def test_hostile_file_names_are_cleaned_for_the_audit_record(client, school, session):
    await confirm(client, school["teacher"], school, name="../../etc/pass\x00wd" + "x" * 300 + ".csv")
    audit = (await session.execute(select(AttendanceUpload))).scalar_one()
    assert "/" not in audit.file_name and "\x00" not in audit.file_name and len(audit.file_name) <= 200


async def test_large_uploads_are_written_in_chunks(client, school, session, monkeypatch):
    import app.routers.attendance as module

    monkeypatch.setattr(module, "UPSERT_CHUNK", 1)
    body = (await confirm(client, school["teacher"], school)).json()
    assert body["saved"] == 2 and await total(session, Attendance) == 2


async def test_excel_files_can_be_confirmed(client, school, session):
    book = Workbook()
    book.active.append(["USN", "Held", "Present"])
    book.active.append(["S1", 40, 30])
    out = io.BytesIO()
    book.save(out)
    response = await confirm(client, school["teacher"], school, out.getvalue(), name="att.xlsx")
    assert response.status_code == 200
    audit = (await session.execute(select(AttendanceUpload))).scalar_one()
    assert audit.file_format == "xlsx"
    assert await rows(session, school["maths"]) == [(40, 30)]
