"""A student's question that matches a stored suggested question gets its stored answer back."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import ChatMessage, Document, Level, Section, Student, SuggestedQuestion
from app.rag.embedder import get_embedder
from app.rag.ingest import ingest_document
from tests.helpers import auth, make_document, make_institute, make_user

LIBRARY = "The library is open from nine in the morning to six in the evening, Monday to Friday."
TRIP_A = "The Class A trip to the science museum is on Friday morning."
SECRET_B = "Class B has a surprise chemistry test on Monday."
STORED_Q = "When is the library open Monday to Friday?"
STORED_A = "It is open from nine to six, Monday to Friday. [1]"


@pytest.fixture(autouse=True)
def settings_for_the_test_stand_in(monkeypatch):
    # The test embedder is cruder than the real model: a paraphrase scores about 0.7, not 0.9.
    monkeypatch.setattr(settings, "RAG_MIN_SIMILARITY", 0.2)
    monkeypatch.setattr(settings, "SUGGESTION_REUSE_MIN_SIMILARITY", 0.6)


@pytest.fixture
async def world(session):
    await make_institute(session, name="Greenfield School")
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    a, b = Section(level_id=level.id, name="A"), Section(level_id=level.id, name="B")
    session.add_all([a, b])
    await session.commit()
    pupil = await make_user(session, "zq-pupil", "student", name="Quincy Zephyr")
    other = await make_user(session, "yk-other", "student", name="Yara Kapoor")
    unplaced = await make_user(session, "un-placed", "student", name="Una Placed")
    teacher = await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")
    session.add_all([Student(user_id=pupil.id, section_id=a.id), Student(user_id=other.id, section_id=b.id)])
    await session.commit()
    docs = {}
    for key, text, kw in (
        ("library", LIBRARY, dict(title="Library rules")),
        ("trip", TRIP_A, dict(title="Class A trip", scope="section", section_id=a.id)),
        ("secret", SECRET_B, dict(title="Class B secret", scope="section", section_id=b.id)),
    ):
        doc = await make_document(session, teacher, text.encode(), f"{key}.txt", **kw)
        await ingest_document(doc.id)
        docs[key] = doc.id
    return dict(pupil=pupil, other=other, unplaced=unplaced, teacher=teacher, docs=docs)


async def store(session, document_id, question=STORED_Q, answer=STORED_A, *, title="Library rules", ordinal=0, model=None):
    embedder = get_embedder()
    session.add(
        SuggestedQuestion(
            document_id=document_id,
            ordinal=ordinal,
            question=question,
            answer=answer,
            sources=[{"n": 1, "title": title, "page": None}],
            embedding=embedder.embed_query(question),
            embedding_model=model or embedder.model_name,
        )
    )
    await session.commit()


def ask(client, user, message):
    return client.post("/api/chat", json={"message": message}, headers=auth(user))


async def test_the_same_question_gets_the_stored_answer_and_no_model_call(client, session, world, provider):
    await store(session, world["docs"]["library"])
    response = await ask(client, world["pupil"], STORED_Q)
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == STORED_A
    assert body["sources"] == [{"n": 1, "title": "Library rules", "page": None}]
    assert provider.calls == []


async def test_a_reused_answer_is_saved_in_the_conversation_like_any_other(client, session, world, provider):
    await store(session, world["docs"]["library"])
    body = (await ask(client, world["pupil"], STORED_Q)).json()
    rows = (await session.execute(select(ChatMessage).order_by(ChatMessage.seq))).scalars().all()
    assert [(m.role, m.content) for m in rows] == [("user", STORED_Q), ("assistant", STORED_A)]
    assert rows[1].sources == [{"n": 1, "title": "Library rules", "page": None}]
    assert (body["question_seq"], body["reply_seq"]) == (rows[0].seq, rows[1].seq)


async def test_a_reworded_question_gets_the_stored_answer_too(client, session, world, provider):
    await store(session, world["docs"]["library"])
    response = await ask(client, world["pupil"], "when is the library open?")
    assert response.json()["reply"] == STORED_A
    assert provider.calls == []


async def test_a_question_about_something_else_still_goes_to_the_model(client, session, world, provider):
    await store(session, world["docs"]["library"])
    response = await ask(client, world["pupil"], "Is the library a quiet place?")
    assert response.json()["reply"] == "Fake answer."
    assert len(provider.calls) == 1


async def test_a_stricter_setting_makes_a_close_question_go_to_the_model(client, session, world, provider, monkeypatch):
    monkeypatch.setattr(settings, "SUGGESTION_REUSE_MIN_SIMILARITY", 0.95)
    await store(session, world["docs"]["library"])
    await ask(client, world["pupil"], "when is the library open?")
    assert len(provider.calls) == 1


async def test_a_value_above_one_turns_reuse_off_even_for_the_same_question(client, session, world, provider, monkeypatch):
    monkeypatch.setattr(settings, "SUGGESTION_REUSE_MIN_SIMILARITY", 1.5)
    await store(session, world["docs"]["library"])
    await ask(client, world["pupil"], STORED_Q)
    assert len(provider.calls) == 1


async def test_another_sections_stored_answer_is_never_given(client, session, world, provider):
    question = "When is the chemistry test on Monday?"
    await store(session, world["docs"]["secret"], question, "Class B has a test on Monday. [1]", title="Class B secret")
    await ask(client, world["pupil"], question)  # Class A
    await ask(client, world["unplaced"], question)  # no section
    assert len(provider.calls) == 2
    response = await ask(client, world["other"], question)  # Class B
    assert response.json()["reply"] == "Class B has a test on Monday. [1]"
    assert len(provider.calls) == 2


async def test_a_section_answer_is_given_to_that_section_and_an_institute_answer_to_everyone(client, session, world, provider):
    await store(session, world["docs"]["library"])
    for user in (world["pupil"], world["other"], world["unplaced"]):
        assert (await ask(client, user, STORED_Q)).json()["reply"] == STORED_A
    assert provider.calls == []


async def test_a_removed_documents_answer_is_not_given(client, session, world, provider):
    await store(session, world["docs"]["library"])
    document = await session.get(Document, world["docs"]["library"])
    document.removed_at, document.removed_reason = datetime.now(timezone.utc), "removed"
    await session.commit()
    await ask(client, world["pupil"], STORED_Q)
    assert len(provider.calls) == 1


async def test_an_answer_stored_with_another_embedding_model_is_not_compared(client, session, world, provider):
    await store(session, world["docs"]["library"], model="some-older-model")
    await ask(client, world["pupil"], STORED_Q)
    assert len(provider.calls) == 1


async def test_the_closest_stored_question_wins(client, session, world, provider):
    await store(session, world["docs"]["library"], "Is the library a quiet place?", "Yes, please be quiet. [1]", ordinal=0)
    await store(session, world["docs"]["library"], STORED_Q, STORED_A, ordinal=1)
    assert (await ask(client, world["pupil"], "When is the library open Monday to Friday?")).json()["reply"] == STORED_A


async def test_if_looking_for_a_stored_answer_fails_the_chat_carries_on(client, session, world, provider, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("the vector search is down")

    monkeypatch.setattr("app.routers.chat.find_stored_answer", broken)
    await store(session, world["docs"]["library"])
    response = await ask(client, world["pupil"], STORED_Q)
    assert response.status_code == 200 and response.json()["reply"] == "Fake answer."


async def test_a_stored_answer_does_not_make_the_assistant_work_without_a_provider(client, session, world):
    await store(session, world["docs"]["library"])
    response = await ask(client, world["pupil"], STORED_Q)
    assert response.status_code == 503  # the administrator has not set up the assistant yet


async def test_a_reused_answer_is_not_logged_as_an_unanswered_question(client, session, world, provider):
    from app.models import UnansweredQuestion

    await store(session, world["docs"]["library"])
    await ask(client, world["pupil"], STORED_Q)
    assert (await session.execute(select(UnansweredQuestion))).first() is None


# ---- the questions offered to a student ------------------------------------------------------


def offered(client, user):
    return client.get("/api/chat/suggestions", headers=auth(user))


async def three(session, document_id, prefix, title):
    for i in range(3):
        await store(session, document_id, f"{prefix} question {i}?", f"{prefix} answer {i}. [1]", title=title, ordinal=i)


async def test_a_student_is_offered_questions_only_from_documents_they_can_see(client, session, world):
    await store(session, world["docs"]["library"], "When is the library open?")
    await store(session, world["docs"]["trip"], "When is the museum trip?", title="Class A trip")
    await store(session, world["docs"]["secret"], "When is the chemistry test?", title="Class B secret")
    assert (await offered(client, world["pupil"])).json() == {"questions": ["When is the museum trip?", "When is the library open?"]}
    assert (await offered(client, world["other"])).json() == {"questions": ["When is the chemistry test?", "When is the library open?"]}
    assert (await offered(client, world["unplaced"])).json() == {"questions": ["When is the library open?"]}


async def test_at_most_four_and_one_from_each_document_before_a_second_from_any(client, session, world):
    await three(session, world["docs"]["library"], "Library", "Library rules")
    await three(session, world["docs"]["trip"], "Trip", "Class A trip")
    questions = (await offered(client, world["pupil"])).json()["questions"]
    assert questions == ["Trip question 0?", "Library question 0?", "Trip question 1?", "Library question 1?"]


async def test_a_removed_documents_questions_are_not_offered(client, session, world):
    await store(session, world["docs"]["library"])
    document = await session.get(Document, world["docs"]["library"])
    document.removed_at, document.removed_reason = datetime.now(timezone.utc), "removed"
    await session.commit()
    assert (await offered(client, world["pupil"])).json() == {"questions": []}


async def test_no_stored_questions_means_an_empty_list(client, world):
    assert (await offered(client, world["pupil"])).json() == {"questions": []}


async def test_only_students_are_offered_questions(client, world):
    assert (await offered(client, world["teacher"])).status_code == 403
    assert (await client.get("/api/chat/suggestions")).status_code == 401
