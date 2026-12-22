from datetime import datetime, timezone

import pytest
from sqlalchemy import delete, func, select

from app.models import Assignment, Level, Section, Student, Subject, UnansweredQuestion, User
from tests.helpers import auth, make_institute, make_user

NO_ANSWER_REPLY = "[NO_ANSWER] I do not have that information. Please ask the office."


@pytest.fixture
async def world(session):
    await make_institute(session, name="Greenfield School")
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    big, small, other = (Section(level_id=level.id, name=n) for n in ("A", "B", "C"))
    maths = Subject(name="Maths")
    session.add_all([big, small, other, maths])
    await session.commit()
    pupils = []
    for i in range(5):  # section A has exactly the minimum number of students
        pupil = await make_user(session, f"a{i}", "student", name=f"Pupil {i}")
        session.add(Student(user_id=pupil.id, section_id=big.id))
        pupils.append(pupil)
    small_pupil = await make_user(session, "b0", "student")
    loner = await make_user(session, "n0", "student")
    session.add(Student(user_id=small_pupil.id, section_id=small.id))
    teacher_a = await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")
    teacher_c = await make_user(session, "t2", "staff", name="Ms Iyer")
    admin = await make_user(session, "admin1", "admin")
    session.add_all(
        [Assignment(staff_id=teacher_a.id, section_id=big.id, subject_id=maths.id), Assignment(staff_id=teacher_c.id, section_id=other.id, subject_id=maths.id)]
    )
    await session.commit()
    return dict(big=big, small=small, pupils=pupils, small_pupil=small_pupil, loner=loner, teacher_a=teacher_a, teacher_c=teacher_c, admin=admin)


def ask(client, user, message):
    return client.post("/api/chat", json={"message": message}, headers=auth(user))


async def rows(session):
    return (await session.execute(select(UnansweredQuestion).order_by(UnansweredQuestion.id))).scalars().all()


# ---- recording ----

async def test_a_question_the_model_could_not_answer_is_recorded_without_any_link_to_the_student(client, world, provider, session):
    provider.replies = [NO_ANSWER_REPLY]
    await ask(client, world["pupils"][0], "What is on the canteen menu?")
    (row,) = await rows(session)
    assert (row.question, row.section_id, row.times_asked) == ("What is on the canteen menu?", world["big"].id, 1)
    assert row.asked_on == datetime.now(timezone.utc).date()
    assert set(UnansweredQuestion.__table__.columns.keys()) == {"id", "asked_on", "section_id", "question", "times_asked"}


async def test_the_section_is_kept_only_when_it_has_at_least_five_students(client, world, provider, session):
    provider.replies = [NO_ANSWER_REPLY]
    await ask(client, world["small_pupil"], "Where is the gym?")  # a section of one
    await ask(client, world["loner"], "Where is the pool?")  # no section at all
    assert [(r.question, r.section_id) for r in await rows(session)] == [("Where is the gym?", None), ("Where is the pool?", None)]


async def test_a_question_that_was_answered_records_nothing(client, world, provider, session):
    provider.replies = ["The library opens at nine."]
    await ask(client, world["pupils"][0], "When does the library open?")
    assert await rows(session) == []


async def test_a_failed_provider_call_records_nothing(client, world, provider, session):
    from app.llm.base import ProviderError

    provider.error = ProviderError("down")
    assert (await ask(client, world["pupils"][0], "Anything?")).status_code == 502
    assert await rows(session) == []


async def test_the_same_question_from_anyone_on_the_same_day_is_counted_not_repeated(client, world, provider, session):
    provider.replies = [NO_ANSWER_REPLY]
    await ask(client, world["pupils"][0], "What is the canteen menu?")
    await ask(client, world["pupils"][1], "  what is THE canteen   menu? ")
    await ask(client, world["pupils"][0], "Where is the gym?")
    assert [(r.question, r.times_asked) for r in await rows(session)] == [("What is the canteen menu?", 2), ("Where is the gym?", 1)]


async def test_deleting_the_chat_or_the_student_leaves_the_list_alone(client, world, provider, session):
    provider.replies = [NO_ANSWER_REPLY]
    await ask(client, world["pupils"][0], "What is the canteen menu?")
    await client.delete("/api/chat/history", headers=auth(world["pupils"][0]))
    await session.execute(delete(User).where(User.id == world["pupils"][0].id))
    await session.commit()
    assert len(await rows(session)) == 1


# ---- who sees the list ----

async def seed(session, world):
    day = datetime.now(timezone.utc).date()
    session.add_all(
        [
            UnansweredQuestion(asked_on=day, section_id=world["big"].id, question="Canteen menu?", times_asked=3),
            UnansweredQuestion(asked_on=day, section_id=world["big"].id, question="Gym timings?", times_asked=1),
            UnansweredQuestion(asked_on=day, section_id=None, question="From a small group", times_asked=2),
        ]
    )
    await session.commit()


async def test_an_admin_sees_everything_most_asked_first(client, world, session):
    await seed(session, world)
    body = (await client.get("/api/unanswered", headers=auth(world["admin"]))).json()
    assert body["total"] == 3
    assert [(i["question"], i["times_asked"]) for i in body["items"]] == [("Canteen menu?", 3), ("From a small group", 2), ("Gym timings?", 1)]
    first = body["items"][0]
    assert (first["section_label"], first["section_id"]) == ("Class 10 / A", world["big"].id) and set(first) == {"id", "asked_on", "section_id", "section_label", "question", "times_asked"}
    assert body["items"][1]["section_label"] is None


async def test_a_teacher_sees_only_the_questions_of_sections_they_teach(client, world, session):
    await seed(session, world)
    mine = (await client.get("/api/unanswered", headers=auth(world["teacher_a"]))).json()
    assert [i["question"] for i in mine["items"]] == ["Canteen menu?", "Gym timings?"]  # not the unlabelled one
    assert (await client.get("/api/unanswered", headers=auth(world["teacher_c"]))).json() == {"total": 0, "items": []}


async def test_the_list_can_be_paged_and_filtered_by_section(client, world, session):
    await seed(session, world)
    page = (await client.get("/api/unanswered", params={"limit": 1, "offset": 1}, headers=auth(world["admin"]))).json()
    assert page["total"] == 3 and [i["question"] for i in page["items"]] == ["From a small group"]
    only_a = (await client.get("/api/unanswered", params={"section_id": world["big"].id}, headers=auth(world["admin"]))).json()
    assert only_a["total"] == 2


async def test_students_and_visitors_cannot_see_or_dismiss_anything(client, world, session):
    await seed(session, world)
    pupil = world["pupils"][0]
    assert (await client.get("/api/unanswered", headers=auth(pupil))).status_code == 403
    assert (await client.delete("/api/unanswered/1", headers=auth(pupil))).status_code == 403
    assert (await client.get("/api/unanswered")).status_code == 401
    assert (await client.delete("/api/unanswered/1")).status_code == 401


async def test_dismissing_follows_the_same_scope(client, world, session):
    await seed(session, world)
    ids = {r.question: r.id for r in await rows(session)}
    assert (await client.delete(f"/api/unanswered/{ids['Canteen menu?']}", headers=auth(world["teacher_c"]))).status_code == 404
    assert (await client.delete(f"/api/unanswered/{ids['From a small group']}", headers=auth(world["teacher_a"]))).status_code == 404
    assert (await client.delete(f"/api/unanswered/{ids['Canteen menu?']}", headers=auth(world["teacher_a"]))).status_code == 204
    assert (await client.delete(f"/api/unanswered/{ids['From a small group']}", headers=auth(world["admin"]))).status_code == 204
    assert (await client.delete("/api/unanswered/99999", headers=auth(world["admin"]))).status_code == 404
    assert [r.question for r in await rows(session)] == ["Gym timings?"]


# ---- a student cannot flood the list ----

async def test_only_so_many_different_questions_are_kept_per_day_and_place(client, world, provider, session, monkeypatch):
    import app.rag.unanswered as unanswered

    monkeypatch.setattr(unanswered, "MAX_DISTINCT_PER_DAY", 3)
    provider.replies = [NO_ANSWER_REPLY]
    for i in range(6):
        await ask(client, world["pupils"][0], f"Junk question number {i}?")
    assert [r.question for r in await rows(session)] == [f"Junk question number {i}?" for i in range(3)]
    await ask(client, world["pupils"][1], "junk QUESTION number 1?")  # one already kept is still counted
    assert [(r.question, r.times_asked) for r in await rows(session)][1] == ("Junk question number 1?", 2)


async def test_the_cap_is_per_place_so_one_section_cannot_hide_anothers_questions(client, world, provider, session, monkeypatch):
    import app.rag.unanswered as unanswered

    monkeypatch.setattr(unanswered, "MAX_DISTINCT_PER_DAY", 2)
    provider.replies = [NO_ANSWER_REPLY]
    for i in range(4):
        await ask(client, world["pupils"][0], f"Flood {i}?")  # section A, which keeps its name
    await ask(client, world["small_pupil"], "A real question from a small group?")  # recorded without a section
    assert sorted(r.question for r in await rows(session)) == ["A real question from a small group?", "Flood 0?", "Flood 1?"]
