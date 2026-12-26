import pytest

from app.models import Level, Section, Subject
from tests.helpers import auth, make_user


@pytest.fixture
async def admin(session):
    return await make_user(session, "admin1", "admin", title="Principal")


@pytest.fixture
async def teacher(session):
    return await make_user(session, "t1", "staff", title="Associate Professor", name="Dr Rao")


@pytest.fixture
async def world(session):
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    a, b = Section(level_id=level.id, name="A"), Section(level_id=level.id, name="B")
    maths, physics = Subject(name="Maths"), Subject(name="Physics")
    session.add_all([a, b, maths, physics])
    await session.commit()
    return {"a": a, "b": b, "maths": maths, "physics": physics}


async def assign(client, admin, staff, section, subject):
    return await client.post(
        "/api/assignments",
        json={"staff_id": staff.id, "section_id": section.id, "subject_id": subject.id},
        headers=auth(admin),
    )


async def test_admin_assigns_and_the_answer_carries_names_and_title(client, admin, teacher, world):
    response = await assign(client, admin, teacher, world["a"], world["maths"])
    assert response.status_code == 201
    body = response.json()
    assert body["staff_name"] == "Dr Rao" and body["staff_title"] == "Associate Professor"
    assert body["level_name"] == "Class 10" and body["section_name"] == "A"
    assert body["subject_name"] == "Maths"


async def test_only_admin_can_assign_or_see_everything(client, admin, teacher, world, session):
    student = await make_user(session, "s1", "student")
    for user in (teacher, student):
        assert (await assign(client, user, teacher, world["a"], world["maths"])).status_code == 403
        assert (await client.get("/api/assignments", headers=auth(user))).status_code == 403


async def test_duplicate_assignment_is_409(client, admin, teacher, world):
    await assign(client, admin, teacher, world["a"], world["maths"])
    assert (await assign(client, admin, teacher, world["a"], world["maths"])).status_code == 409


async def test_same_teacher_may_teach_other_subjects_and_sections(client, admin, teacher, world):
    for section, subject in ((world["a"], world["maths"]), (world["a"], world["physics"]), (world["b"], world["maths"])):
        assert (await assign(client, admin, teacher, section, subject)).status_code == 201


async def test_only_active_staff_can_be_assigned(client, admin, world, session):
    student = await make_user(session, "s1", "student")
    other_admin = await make_user(session, "admin2", "admin")
    gone = await make_user(session, "t2", "staff", active=False)
    for person in (student, other_admin, gone):
        response = await assign(client, admin, person, world["a"], world["maths"])
        assert response.status_code == 422, person.login_id


async def test_unknown_staff_section_or_subject_is_404(client, admin, teacher, world):
    ghost = type("Ghost", (), {"id": 9999})()
    assert (await assign(client, admin, ghost, world["a"], world["maths"])).status_code == 404
    assert (
        await client.post(
            "/api/assignments",
            json={"staff_id": teacher.id, "section_id": 9999, "subject_id": world["maths"].id},
            headers=auth(admin),
        )
    ).status_code == 404
    assert (
        await client.post(
            "/api/assignments",
            json={"staff_id": teacher.id, "section_id": world["a"].id, "subject_id": 9999},
            headers=auth(admin),
        )
    ).status_code == 404


async def test_admin_lists_with_filters(client, admin, teacher, world, session):
    other = await make_user(session, "t2", "staff", title="Lecturer")
    await assign(client, admin, teacher, world["a"], world["maths"])
    await assign(client, admin, other, world["b"], world["physics"])
    everything = (await client.get("/api/assignments", headers=auth(admin))).json()
    assert len(everything) == 2
    by_staff = (await client.get(f"/api/assignments?staff_id={other.id}", headers=auth(admin))).json()
    assert [x["subject_name"] for x in by_staff] == ["Physics"]
    by_section = (await client.get(f"/api/assignments?section_id={world['a'].id}", headers=auth(admin))).json()
    assert [x["staff_name"] for x in by_section] == ["Dr Rao"]


async def test_staff_sees_only_their_own_assignments(client, admin, teacher, world, session):
    other = await make_user(session, "t2", "staff", title="Lecturer")
    await assign(client, admin, teacher, world["a"], world["maths"])
    await assign(client, admin, other, world["b"], world["physics"])
    mine = await client.get("/api/me/assignments", headers=auth(teacher))
    assert mine.status_code == 200
    assert [(x["section_name"], x["subject_name"]) for x in mine.json()] == [("A", "Maths")]


async def test_students_and_admins_have_no_me_assignments(client, admin, session):
    student = await make_user(session, "s1", "student")
    assert (await client.get("/api/me/assignments", headers=auth(student))).status_code == 403
    assert (await client.get("/api/me/assignments", headers=auth(admin))).status_code == 403


async def test_delete_assignment(client, admin, teacher, world):
    made = (await assign(client, admin, teacher, world["a"], world["maths"])).json()
    assert (await client.delete(f"/api/assignments/{made['id']}", headers=auth(admin))).status_code == 204
    assert (await client.get("/api/assignments", headers=auth(admin))).json() == []
    assert (await client.delete(f"/api/assignments/{made['id']}", headers=auth(admin))).status_code == 404


# ---- several sections and subjects at once ------------------------------------------------


def bulk(client, user, staff, sections, subjects):
    return client.post(
        "/api/assignments/bulk",
        json={"staff_id": staff.id, "section_ids": [s.id for s in sections], "subject_ids": [s.id for s in subjects]},
        headers=auth(user),
    )


async def listed(client, admin):
    return (await client.get("/api/assignments", headers=auth(admin))).json()


async def test_bulk_assigns_every_section_and_subject_combination(client, admin, teacher, world):
    response = await bulk(client, admin, teacher, [world["a"], world["b"]], [world["maths"], world["physics"]])
    assert response.status_code == 201
    assert response.json() == {"created": 4, "already_existed": 0}
    rows = await listed(client, admin)
    assert sorted((r["section_name"], r["subject_name"]) for r in rows) == [
        ("A", "Maths"), ("A", "Physics"), ("B", "Maths"), ("B", "Physics"),
    ]


async def test_bulk_skips_what_already_exists_and_says_so(client, admin, teacher, world):
    await assign(client, admin, teacher, world["a"], world["maths"])
    response = await bulk(client, admin, teacher, [world["a"], world["b"]], [world["maths"]])
    assert response.status_code == 201
    assert response.json() == {"created": 1, "already_existed": 1}
    assert len(await listed(client, admin)) == 2
    # Doing the same again changes nothing and is not an error.
    again = await bulk(client, admin, teacher, [world["a"], world["b"]], [world["maths"]])
    assert again.json() == {"created": 0, "already_existed": 2}


async def test_bulk_repeated_ids_in_the_request_count_once(client, admin, teacher, world):
    response = await bulk(client, admin, teacher, [world["a"], world["a"]], [world["maths"], world["maths"]])
    assert response.json() == {"created": 1, "already_existed": 0}


async def test_bulk_is_all_or_nothing_when_one_id_is_unknown(client, admin, teacher, world):
    from types import SimpleNamespace

    ghost = SimpleNamespace(id=99999)
    for sections, subjects in (([world["a"], ghost], [world["maths"]]), ([world["a"]], [world["maths"], ghost])):
        assert (await bulk(client, admin, teacher, sections, subjects)).status_code == 404
    assert await listed(client, admin) == []


@pytest.mark.parametrize("which", ["no_sections", "no_subjects"])
async def test_bulk_needs_at_least_one_of_each(client, admin, teacher, world, which):
    sections = [] if which == "no_sections" else [world["a"]]
    subjects = [] if which == "no_subjects" else [world["maths"]]
    assert (await bulk(client, admin, teacher, sections, subjects)).status_code == 422


async def test_bulk_refuses_an_absurd_number_of_combinations(client, admin, teacher, world, monkeypatch):
    from app.routers import assignments

    monkeypatch.setattr(assignments, "MAX_BULK", 3)
    assert (await bulk(client, admin, teacher, [world["a"], world["b"]], [world["maths"], world["physics"]])).status_code == 422
    assert await listed(client, admin) == []
    assert (await bulk(client, admin, teacher, [world["a"], world["b"]], [world["maths"]])).status_code == 201


async def test_bulk_only_for_active_staff_and_only_by_admin(client, admin, teacher, world, session):
    student = await make_user(session, "s1", "student")
    off = await make_user(session, "t2", "staff", active=False)
    assert (await bulk(client, admin, student, [world["a"]], [world["maths"]])).status_code == 422
    assert (await bulk(client, admin, off, [world["a"]], [world["maths"]])).status_code == 422
    assert (await bulk(client, teacher, teacher, [world["a"]], [world["maths"]])).status_code == 403
    assert await listed(client, admin) == []


async def test_bulk_two_requests_at_once_do_not_create_duplicates(client, admin, teacher, world):
    import asyncio

    results = await asyncio.gather(
        *[bulk(client, admin, teacher, [world["a"], world["b"]], [world["maths"]]) for _ in range(2)]
    )
    assert [r.status_code for r in results] == [201, 201]
    assert sum(r.json()["created"] for r in results) == 2
    assert len(await listed(client, admin)) == 2
