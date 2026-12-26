import pytest

from app.models import Institute, Role
from tests.helpers import auth, make_institute, make_user

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 32
WEBP = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"0" * 32


@pytest.fixture
async def world(session):
    institute = await make_institute(session, name="Test Institute", institute_type="university", term_label="semester")
    admin = await make_user(session, "admin1", Role.admin, title="Principal")
    staff = await make_user(session, "staff1", Role.staff, title="Lecturer")
    student = await make_user(session, "stu1", Role.student)
    return institute, admin, staff, student


def put_logo(client, user, content, name="logo.png", content_type="image/png"):
    return client.put(
        "/api/admin/institute/logo", headers=auth(user), files={"file": (name, content, content_type)}
    )


async def test_public_profile_404_when_not_configured(client):
    response = await client.get("/api/institute")
    assert response.status_code == 404
    assert response.json()["detail"] == "not_configured"


async def test_public_profile_has_no_admin_fields(client, world):
    body = (await client.get("/api/institute")).json()
    assert body == {
        "name": "Test Institute",
        "institute_type": "university",
        "term_label": "semester",
        "has_logo": False,
        "staff_font": "plain",
        "student_font": "pixel",
        "staff_signup_enabled": False,  # public on purpose: the sign-in page decides from it whether to offer sign-up
    }


async def test_admin_profile_has_admin_fields(client, world):
    _, admin, _, _ = world
    body = (await client.get("/api/admin/institute", headers=auth(admin))).json()
    assert body["attendance_threshold"] == 75
    assert body["staff_can_upload_institute_docs"] is True


async def test_only_admin_can_use_admin_endpoints(client, world):
    _, admin, staff, student = world
    for user in (staff, student):
        assert (await client.get("/api/admin/institute", headers=auth(user))).status_code == 403
        assert (await client.patch("/api/admin/institute", headers=auth(user), json={"name": "X"})).status_code == 403
        assert (await put_logo(client, user, PNG)).status_code == 403
    assert (await client.get("/api/admin/institute")).status_code == 401


async def test_patch_updates_only_the_fields_sent(client, world, session):
    _, admin, _, _ = world
    response = await client.patch(
        "/api/admin/institute", headers=auth(admin), json={"name": "Renamed", "attendance_threshold": 80}
    )
    assert response.status_code == 200
    institute = await session.get(Institute, 1)
    await session.refresh(institute)
    assert (institute.name, institute.attendance_threshold) == ("Renamed", 80)
    assert institute.term_label == "semester"
    assert institute.staff_can_upload_institute_docs is True


@pytest.mark.parametrize(
    "bad",
    [{"attendance_threshold": 101}, {"attendance_threshold": -1}, {"institute_type": "college"}, {"name": "  "}, {"term_label": ""}],
)
async def test_patch_validation(client, world, bad):
    _, admin, _, _ = world
    assert (await client.patch("/api/admin/institute", headers=auth(admin), json=bad)).status_code == 422


async def test_toggle_switch_roundtrip(client, world):
    _, admin, _, _ = world
    for value in (False, True):
        response = await client.patch(
            "/api/admin/institute", headers=auth(admin), json={"staff_can_upload_institute_docs": value}
        )
        assert response.json()["staff_can_upload_institute_docs"] is value


async def test_turning_the_switch_off_changes_only_the_flag(client, world, session):
    _, admin, _, _ = world
    await client.patch("/api/admin/institute", headers=auth(admin), json={"staff_can_upload_institute_docs": False})
    institute = await session.get(Institute, 1)
    await session.refresh(institute)
    assert (institute.name, institute.attendance_threshold, institute.term_label) == ("Test Institute", 75, "semester")


@pytest.mark.parametrize("content,mime", [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")])
async def test_logo_accepted_and_served_with_detected_type(client, world, content, mime):
    _, admin, _, _ = world
    assert (await put_logo(client, admin, content, content_type="application/octet-stream")).status_code == 204
    served = await client.get("/api/institute/logo")
    assert served.status_code == 200
    assert served.content == content
    assert served.headers["content-type"] == mime
    assert served.headers["x-content-type-options"] == "nosniff"
    assert (await client.get("/api/institute")).json()["has_logo"] is True


async def test_logo_404_when_none(client, world):
    assert (await client.get("/api/institute/logo")).status_code == 404


@pytest.mark.parametrize(
    "content,name,mime",
    [
        (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "logo.svg", "image/svg+xml"),
        (b'<svg xmlns="http://www.w3.org/2000/svg"/>', "logo.png", "image/png"),
        (b"<html><script>alert(1)</script></html>", "logo.png", "image/png"),
        (b"GIF89a" + b"0" * 20, "logo.png", "image/png"),
    ],
)
async def test_logo_wrong_content_refused_whatever_the_name(client, world, content, name, mime):
    _, admin, _, _ = world
    assert (await put_logo(client, admin, content, name=name, content_type=mime)).status_code == 415
    assert (await client.get("/api/institute/logo")).status_code == 404


async def test_logo_empty_refused(client, world):
    _, admin, _, _ = world
    assert (await put_logo(client, admin, b"")).status_code == 422


async def test_logo_over_1mb_413(client, world):
    _, admin, _, _ = world
    assert (await put_logo(client, admin, PNG + b"0" * (1_048_576))).status_code == 413
    assert (await put_logo(client, admin, PNG + b"0" * (1_048_576 - len(PNG)))).status_code == 204


async def test_info_text_starts_empty_and_the_admin_can_set_and_clear_it(client, world):
    _, admin, _, _ = world
    assert (await client.get("/api/admin/institute", headers=auth(admin))).json()["info_text"] == ""
    text = "Library is open 9 to 5.\nFees are paid at the office."
    saved = await client.patch("/api/admin/institute", json={"info_text": f"  {text}  "}, headers=auth(admin))
    assert saved.status_code == 200 and saved.json()["info_text"] == text
    cleared = await client.patch("/api/admin/institute", json={"info_text": ""}, headers=auth(admin))
    assert cleared.json()["info_text"] == ""


async def test_info_text_is_limited_and_cannot_be_null(client, world):
    _, admin, _, _ = world
    assert (await client.patch("/api/admin/institute", json={"info_text": "x" * 4000}, headers=auth(admin))).status_code == 200
    assert (await client.patch("/api/admin/institute", json={"info_text": "x" * 4001}, headers=auth(admin))).status_code == 422
    assert (await client.patch("/api/admin/institute", json={"info_text": None}, headers=auth(admin))).status_code == 422


async def test_info_text_is_not_part_of_the_public_profile_and_staff_cannot_change_it(client, world):
    _, admin, staff, student = world
    await client.patch("/api/admin/institute", json={"info_text": "internal notes"}, headers=auth(admin))
    assert "info_text" not in (await client.get("/api/institute")).json()
    for user in (staff, student):
        response = await client.patch("/api/admin/institute", json={"info_text": "x"}, headers=auth(user))
        assert response.status_code == 403


async def test_each_side_can_be_given_either_font(client, world, session):
    _, admin, _, _ = world
    response = await client.patch(
        "/api/admin/institute", headers=auth(admin), json={"staff_font": "pixel", "student_font": "plain"}
    )
    assert response.status_code == 200
    assert (response.json()["staff_font"], response.json()["student_font"]) == ("pixel", "plain")
    public = (await client.get("/api/institute")).json()
    assert (public["staff_font"], public["student_font"]) == ("pixel", "plain")
    institute = await session.get(Institute, 1)
    await session.refresh(institute)
    assert (institute.staff_font, institute.student_font) == ("pixel", "plain")


@pytest.mark.parametrize("change", [{"staff_font": "comic"}, {"student_font": ""}, {"staff_font": None}, {"student_font": 1}])
async def test_unknown_fonts_are_refused(client, world, change):
    _, admin, _, _ = world
    response = await client.patch("/api/admin/institute", headers=auth(admin), json=change)
    assert response.status_code == 422


async def test_changing_one_font_leaves_the_other(client, world):
    _, admin, _, _ = world
    await client.patch("/api/admin/institute", headers=auth(admin), json={"student_font": "plain"})
    body = (await client.get("/api/admin/institute", headers=auth(admin))).json()
    assert (body["staff_font"], body["student_font"]) == ("plain", "plain")
