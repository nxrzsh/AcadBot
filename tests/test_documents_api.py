import pytest
from fpdf import FPDF
from sqlalchemy import func, select

from app.config import settings
from app.models import Assignment, Chunk, Document, Level, Section, Student, Subject
from tests.helpers import auth, make_institute, make_user

URL = "/api/documents"
TEXT = b"The library is open from nine in the morning to six in the evening on weekdays."


def pdf_bytes(pages):
    pdf = FPDF()
    for text in pages:
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        if text:
            pdf.multi_cell(0, 8, text)
    return bytes(pdf.output())


@pytest.fixture
async def school(session):
    institute = await make_institute(session)
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    a, b = Section(level_id=level.id, name="A"), Section(level_id=level.id, name="B")
    maths, physics = Subject(name="Maths"), Subject(name="Physics")
    session.add_all([a, b, maths, physics])
    await session.commit()
    admin = await make_user(session, "admin1", "admin", name="Priya Nair", title="Principal")
    rao = await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")
    iyer = await make_user(session, "t2", "staff", name="Ms Iyer", title="Assistant Professor")
    pupil = await make_user(session, "S1", "student")
    session.add(Student(user_id=pupil.id, section_id=a.id))
    session.add_all(
        [
            Assignment(staff_id=rao.id, section_id=a.id, subject_id=maths.id),
            Assignment(staff_id=iyer.id, section_id=b.id, subject_id=physics.id),
        ]
    )
    await session.commit()
    return dict(institute=institute, a=a, b=b, maths=maths, physics=physics, admin=admin, rao=rao, iyer=iyer, pupil=pupil)


async def upload(client, user, data=TEXT, name="rules.txt", **form):
    form = {"scope": "institute", **form}
    return await client.post(URL, files={"file": (name, data, "application/octet-stream")}, data=form, headers=auth(user))


async def section_upload(client, user, school, **kw):
    return await upload(client, user, scope="section", section_id=str(school["a"].id), **kw)


# ---- who may upload where ----

async def test_a_teacher_uploads_to_their_section_and_it_becomes_searchable(client, school, session):
    response = await section_upload(client, school["rao"], school, subject_id=str(school["maths"].id), title="Library hours")
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "processing" and "content" not in body
    assert (body["title"], body["scope"], body["section_label"], body["subject_label"]) == ("Library hours", "section", "Class 10 / A", "Maths")
    assert (body["uploader_name"], body["uploader_title"], body["file_format"], body["file_size"]) == ("Dr Rao", "Lecturer", "txt", len(TEXT))

    detail = (await client.get(f"{URL}/{body['id']}", headers=auth(school["rao"]))).json()
    assert (detail["status"], detail["chunk_count"], detail["error"]) == ("ready", 1, None)


async def test_a_teacher_cannot_upload_to_a_section_they_do_not_teach(client, school):
    other = await upload(client, school["rao"], scope="section", section_id=str(school["b"].id))
    wrong_subject = await section_upload(client, school["rao"], school, subject_id=str(school["physics"].id))
    assert (other.status_code, wrong_subject.status_code) == (403, 403)


async def test_an_admin_uploads_anywhere(client, school):
    for kw in ({"scope": "institute"}, {"scope": "section", "section_id": str(school["b"].id), "subject_id": str(school["maths"].id)}):
        assert (await upload(client, school["admin"], **kw)).status_code == 202


async def test_the_switch_controls_institute_wide_uploads_by_teachers_only(client, school, session):
    assert (await upload(client, school["rao"])).status_code == 202
    school["institute"].staff_can_upload_institute_docs = False
    await session.commit()
    refused = await upload(client, school["rao"], name="other.txt")
    assert refused.status_code == 403 and "switched off" in refused.json()["detail"]
    assert (await section_upload(client, school["rao"], school)).status_code == 202  # their own section is still fine
    assert (await upload(client, school["admin"], name="admin.txt")).status_code == 202


async def test_students_and_visitors_cannot_use_any_document_endpoint(client, school):
    assert (await upload(client, school["pupil"])).status_code == 403
    for method, url in (("get", URL), ("get", f"{URL}/1"), ("delete", f"{URL}/1")):
        assert (await getattr(client, method)(url, headers=auth(school["pupil"]))).status_code == 403
        assert (await getattr(client, method)(url)).status_code == 401
    assert (await client.post(URL, files={"file": ("a.txt", TEXT)}, data={"scope": "institute"})).status_code == 401


# ---- what is accepted ----

@pytest.mark.parametrize(
    "name, data, form, status",
    [
        ("program.exe", b"MZ....", {}, 422),
        ("fake.pdf", b"not a pdf", {}, 422),
        ("empty.txt", b"", {}, 422),
        ("rules.txt", TEXT, {"scope": "class"}, 422),
        ("rules.txt", TEXT, {"scope": "section"}, 422),  # a section document needs a section
        ("rules.txt", TEXT, {"scope": "institute", "section_id": "1"}, 422),
        ("rules.txt", TEXT, {"scope": "institute", "subject_id": "1"}, 422),
        ("rules.txt", TEXT, {"scope": "section", "section_id": "9999"}, 404),
        ("rules.txt", TEXT, {"scope": "section", "section_id": "SECTION_A", "subject_id": "9999"}, 404),
        ("rules.txt", TEXT, {"title": "x" * 201}, 422),
    ],
)
async def test_bad_uploads_are_refused_with_a_reason(client, school, name, data, form, status):
    form = {k: (str(school["a"].id) if v == "SECTION_A" else v) for k, v in form.items()}
    response = await upload(client, school["admin"], data=data, name=name, **form)
    assert response.status_code == status and isinstance(response.json()["detail"], (str, list))


async def test_a_file_over_the_size_limit_is_refused(client, school, session):
    big = b"a " * (2 * 1024 * 1024 + 1)  # just over 4 MB, the default limit
    response = await upload(client, school["admin"], data=big)
    assert response.status_code == 413
    assert (await session.execute(select(func.count()).select_from(Document))).scalar_one() == 0


async def test_the_title_defaults_to_the_file_name_and_hostile_names_are_cleaned(client, school):
    plain = (await upload(client, school["admin"], name="Hostel rules.txt")).json()
    assert plain["title"] == "Hostel rules"
    hostile = (await upload(client, school["admin"], name="../../etc/passwd.txt")).json()
    assert hostile["file_name"] == "passwd.txt" and "/" not in hostile["title"]


def test_the_file_name_cleaner_drops_paths_and_control_characters():
    from app.uploads import clean_file_name

    assert clean_file_name("..\\..\\etc/pass\x07wd.txt") == "passwd.txt"
    assert clean_file_name("") == clean_file_name(None) == "upload"
    assert len(clean_file_name("a" * 500 + ".txt")) == 200


async def test_a_scan_is_accepted_for_reading_and_then_reported_as_failed(client, school):
    response = await upload(client, school["admin"], data=pdf_bytes(["", ""]), name="scan.pdf")
    assert response.status_code == 202
    detail = (await client.get(f"{URL}/{response.json()['id']}", headers=auth(school["admin"]))).json()
    assert detail["status"] == "failed" and "scanned" in detail["error"]


# ---- looking at and removing documents ----

async def test_re_uploading_the_same_file_replaces_it(client, school):
    first = (await upload(client, school["admin"], name="rules.txt")).json()
    second = (await upload(client, school["admin"], data=b"Library opens at eight now.", name="Rules.txt")).json()
    listed = (await client.get(URL, headers=auth(school["admin"]))).json()
    assert [d["id"] for d in listed["items"]] == [second["id"]] and listed["total"] == 1
    assert (await client.get(f"{URL}/{first['id']}", headers=auth(school["admin"]))).status_code == 404


async def test_the_list_shows_only_your_own_live_documents_newest_first(client, school):
    mine = [(await section_upload(client, school["rao"], school, name=f"m{i}.txt")).json()["id"] for i in range(3)]
    await upload(client, school["iyer"], scope="section", section_id=str(school["b"].id), name="theirs.txt")
    gone = (await section_upload(client, school["rao"], school, name="gone.txt")).json()["id"]
    await client.delete(f"{URL}/{gone}", headers=auth(school["rao"]))
    page = (await client.get(URL, headers=auth(school["rao"]))).json()
    assert page["total"] == 3 and [d["id"] for d in page["items"]] == mine[::-1]
    assert [d["id"] for d in (await client.get(URL, params={"limit": 2, "offset": 2}, headers=auth(school["rao"]))).json()["items"]] == [mine[0]]


async def test_the_list_tells_the_browser_the_size_limit_in_force(client, school, monkeypatch):
    page = (await client.get(URL, headers=auth(school["rao"]))).json()
    assert page["max_file_bytes"] == 4 * 1024 * 1024
    monkeypatch.setattr(settings, "MAX_REQUEST_BYTES", 3 * 1024 * 1024)
    assert (await client.get(URL, headers=auth(school["rao"]))).json()["max_file_bytes"] == 2 * 1024 * 1024


async def test_only_the_uploader_or_an_admin_can_see_or_remove_a_document(client, school, session):
    doc_id = (await section_upload(client, school["rao"], school)).json()["id"]
    assert (await client.get(f"{URL}/{doc_id}", headers=auth(school["iyer"]))).status_code == 404
    assert (await client.delete(f"{URL}/{doc_id}", headers=auth(school["iyer"]))).status_code == 404
    assert (await client.get(f"{URL}/{doc_id}", headers=auth(school["admin"]))).status_code == 200
    assert (await session.get(Document, doc_id)).removed_at is None  # nothing happened to it


async def test_removing_a_document_records_who_and_takes_its_text_out_of_search(client, school, session):
    doc_id = (await section_upload(client, school["rao"], school)).json()["id"]
    assert (await client.delete(f"{URL}/{doc_id}", headers=auth(school["admin"]))).status_code == 204
    document = await session.get(Document, doc_id)
    await session.refresh(document)
    assert (document.removed_reason, document.removed_by_name, document.content) == ("removed", "Priya Nair", None)
    assert (await session.execute(select(func.count()).select_from(Chunk))).scalar_one() == 0
    assert (await client.get(f"{URL}/{doc_id}", headers=auth(school["rao"]))).status_code == 404
    assert (await client.delete(f"{URL}/{doc_id}", headers=auth(school["admin"]))).status_code == 404
