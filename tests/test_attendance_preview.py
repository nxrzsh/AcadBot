import hashlib
import io
from datetime import date, timedelta

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.models import Assignment, Attendance, AttendanceUpload, Level, Section, Student, Subject
from tests.helpers import auth, make_user

PREVIEW = "/api/attendance/preview"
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
    session.add(Assignment(staff_id=teacher.id, section_id=a.id, subject_id=maths.id))
    await session.commit()
    return {"a": a, "b": b, "maths": maths, "physics": physics, "pupils": pupils, "teacher": teacher}


async def preview(client, user, school, text=HEADER + "S1,40,32\nS2,40,40\n", section="a", subject="maths", **form):
    data = text if isinstance(text, bytes) else text.encode()
    fields = {"section_id": str(school[section].id), "subject_id": str(school[subject].id), **form}
    return await client.post(
        PREVIEW, files={"file": ("att.csv", data, "text/csv")}, data=fields, headers=auth(user)
    )


async def total(session, table):
    return (await session.execute(select(func.count()).select_from(table))).scalar_one()


async def test_assigned_teacher_previews_and_nothing_is_saved(client, school, session):
    text = HEADER + "S1,40,32\nS2,40,40\n"
    response = await preview(client, school["teacher"], school, text)
    assert response.status_code == 200
    body = response.json()
    assert (body["accepted"], body["skipped"], body["replacing"], body["total_rows"]) == (2, 0, 0, 2)
    assert body["section_label"] == "Class 10 / A" and body["subject_label"] == "Maths"
    assert body["as_of"] == date.today().isoformat() and body["format"] == "csv"
    assert body["file_sha256"] == hashlib.sha256(text.encode()).hexdigest()
    assert await total(session, Attendance) == 0 and await total(session, AttendanceUpload) == 0


async def test_students_of_other_sections_unknown_ids_and_staff_ids_are_skipped_the_same_way(client, school):
    text = HEADER + "S1,40,32\nS3,40,30\nNOBODY,40,30\nt1,40,30\n"
    body = (await preview(client, school["teacher"], school, text)).json()
    assert (body["accepted"], body["skipped"]) == (1, 3)
    assert [e["row"] for e in body["errors"]] == [3, 4, 5]
    assert {e["message"] for e in body["errors"][:1]} == {
        "Student ID S3 is not a student of Class 10 / A"
    }
    assert body["errors"][1]["message"].endswith("is not a student of Class 10 / A")  # same wording: no probing


async def test_ids_match_ignoring_case(client, school):
    body = (await preview(client, school["teacher"], school, HEADER + "s1,40,32\n")).json()
    assert body["accepted"] == 1


async def test_teacher_must_be_assigned_to_both_the_section_and_the_subject(client, school):
    teacher = school["teacher"]
    assert (await preview(client, teacher, school, subject="physics")).status_code == 403  # right section
    assert (await preview(client, teacher, school, section="b")).status_code == 403  # right subject


async def test_admin_may_upload_for_any_pair(client, school, session):
    admin = await make_user(session, "admin1", "admin")
    assert (await preview(client, admin, school, subject="physics")).status_code == 200


async def test_students_and_visitors_cannot_preview(client, school):
    assert (await preview(client, school["pupils"]["S1"], school)).status_code == 403
    anon = await client.post(PREVIEW, files={"file": ("a.csv", b"x", "text/csv")}, data={"section_id": "1", "subject_id": "1"})
    assert anon.status_code == 401


async def test_unknown_section_or_subject_is_404(client, school, session):
    admin = await make_user(session, "admin1", "admin")
    bad = await client.post(
        PREVIEW,
        files={"file": ("a.csv", HEADER.encode() + b"S1,1,1\n", "text/csv")},
        data={"section_id": "9999", "subject_id": str(school["maths"].id)},
        headers=auth(admin),
    )
    assert bad.status_code == 404
    bad = await client.post(
        PREVIEW,
        files={"file": ("a.csv", HEADER.encode() + b"S1,1,1\n", "text/csv")},
        data={"section_id": str(school["a"].id), "subject_id": "9999"},
        headers=auth(admin),
    )
    assert bad.status_code == 404


async def test_rows_that_replace_older_numbers_are_counted(client, school, session):
    session.add(
        Attendance(
            student_id=school["pupils"]["S1"].id,
            subject_id=school["maths"].id,
            classes_held=30,
            classes_attended=20,
            as_of_date=date.today() - timedelta(days=30),
        )
    )
    await session.commit()
    body = (await preview(client, school["teacher"], school)).json()
    assert body["accepted"] == 2 and body["replacing"] == 1


async def test_as_of_date_defaults_to_today_and_cannot_be_in_the_future(client, school):
    chosen = (date.today() - timedelta(days=3)).isoformat()
    assert (await preview(client, school["teacher"], school, as_of=chosen)).json()["as_of"] == chosen
    future = (date.today() + timedelta(days=2)).isoformat()
    assert (await preview(client, school["teacher"], school, as_of=future)).status_code == 422
    assert (await preview(client, school["teacher"], school, as_of="yesterday")).status_code == 422


async def test_file_level_problems_are_422_or_413(client, school):
    teacher = school["teacher"]
    wrong = await preview(client, teacher, school, "Name,Marks\nAsha,90\n")
    assert wrong.status_code == 422 and "Name, Marks" in wrong.json()["detail"]
    assert (await preview(client, teacher, school, "")).status_code == 422
    big = HEADER + "S1,10,9," + "x" * (2 * 1024 * 1024)
    assert (await preview(client, teacher, school, big)).status_code == 413


async def test_excel_files_work_end_to_end(client, school):
    book = Workbook()
    book.active.append(["Roll No", "Total Classes", "Classes Attended"])
    book.active.append(["S1", 40, 32])
    out = io.BytesIO()
    book.save(out)
    response = await preview(client, school["teacher"], school, out.getvalue())
    assert response.status_code == 200
    assert response.json()["format"] == "xlsx" and response.json()["accepted"] == 1


async def test_only_the_first_200_errors_are_listed(client, school):
    text = HEADER + "".join(f"X{i},10,9\n" for i in range(250))
    body = (await preview(client, school["teacher"], school, text)).json()
    assert body["error_count"] == 250 and len(body["errors"]) == 200


async def test_pdf_files_work_end_to_end(client, school):
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    with pdf.table(col_widths=(1, 1.4, 1.4)) as table:
        for values in (["Roll No", "Total Classes", "Classes Attended"], ["S1", "40", "32"], ["S2", "40", "40"]):
            row = table.row()
            for value in values:
                row.cell(value)
    response = await preview(client, school["teacher"], school, bytes(pdf.output()))
    assert response.status_code == 200
    assert response.json()["format"] == "pdf" and response.json()["accepted"] == 2
