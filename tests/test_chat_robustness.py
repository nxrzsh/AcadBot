import asyncio
import time

import pytest
from sqlalchemy import func, select

from app.llm.base import ProviderError
from app.models import ChatMessage, Student
from app.routers.ai_settings import get_active_provider
from tests.helpers import FakeProvider, auth, make_institute, make_user


class Echo(FakeProvider):
    """Answers with the question it was asked, so a mix-up between students would be visible."""

    def __init__(self, delay=0.0, fail_on=()):
        super().__init__(delay=delay)
        self.fail_on = fail_on

    async def complete(self, system, messages, max_tokens=600):
        await super().complete(system, messages, max_tokens)
        question = messages[-1]["content"]
        if question in self.fail_on:
            raise ProviderError("down")
        return f"echo: {question}"


@pytest.fixture
def use_provider():
    from app.main import app

    def install(fake):
        app.dependency_overrides[get_active_provider] = lambda: fake
        return fake

    yield install
    app.dependency_overrides.pop(get_active_provider, None)


@pytest.fixture
async def institute(session):
    return await make_institute(session)


async def students(session, count):
    return [await make_user(session, f"s{i}", "student") for i in range(count)]


def ask(client, user, message):
    return client.post("/api/chat", json={"message": message}, headers=auth(user))


async def test_thirty_students_asking_at_once_are_all_answered_without_waiting_in_line(client, session, institute, use_provider):
    pupils = await students(session, 30)
    use_provider(Echo(delay=0.5))
    started = time.monotonic()
    responses = await asyncio.gather(*(ask(client, p, f"question from {p.login_id}") for p in pupils))
    elapsed = time.monotonic() - started
    assert [r.status_code for r in responses] == [200] * 30
    assert elapsed < 5, f"30 slow answers took {elapsed:.1f}s: they were handled one after another"
    assert all(r.json()["reply"] == f"echo: question from s{i}" for i, r in enumerate(responses))


async def test_every_student_ends_up_with_only_their_own_messages(client, session, institute, use_provider):
    pupils = await students(session, 12)
    use_provider(Echo(delay=0.1))
    await asyncio.gather(*(ask(client, p, f"from {p.login_id}") for p in pupils))
    for p in pupils:
        rows = (await session.execute(select(ChatMessage).where(ChatMessage.user_id == p.id).order_by(ChatMessage.seq))).scalars().all()
        assert [(r.seq, r.content) for r in rows] == [(1, f"from {p.login_id}"), (2, f"echo: from {p.login_id}")]


async def test_one_students_failure_does_not_touch_the_others(client, session, institute, use_provider):
    pupils = await students(session, 6)
    use_provider(Echo(delay=0.1, fail_on=("from s2",)))
    responses = await asyncio.gather(*(ask(client, p, f"from {p.login_id}") for p in pupils))
    assert [r.status_code for r in responses] == [200, 200, 502, 200, 200, 200]
    stored = await session.scalar(select(func.count()).select_from(ChatMessage))
    assert stored == 10


async def test_a_question_with_a_nul_character_does_not_crash_the_server(client, session, institute, use_provider):
    (pupil,) = await students(session, 1)
    fake = use_provider(Echo())
    response = await ask(client, pupil, "hello\x00world")
    assert response.status_code == 200
    assert "\x00" not in fake.calls[0][1][-1]["content"] and "\x00" not in response.json()["reply"]


async def test_a_question_that_is_only_a_nul_character_is_refused(client, session, institute, use_provider):
    (pupil,) = await students(session, 1)
    fake = use_provider(Echo())
    assert (await ask(client, pupil, "\x00\x00")).status_code == 422 and fake.calls == []


async def test_an_answer_with_a_nul_character_is_cleaned_not_fatal(client, session, institute, use_provider):
    (pupil,) = await students(session, 1)
    use_provider(FakeProvider(replies=["good\x00answer"]))
    response = await ask(client, pupil, "hi")
    assert response.status_code == 200 and response.json()["reply"] == "goodanswer"


async def test_other_languages_and_emoji_survive_the_round_trip(client, session, institute, use_provider):
    (pupil,) = await students(session, 1)
    use_provider(Echo())
    text = "హలో 你好 नमस्ते 😀 \"quotes\" {braces} %s <b>tags</b>"
    response = await ask(client, pupil, text)
    assert response.json()["reply"] == f"echo: {text}"
    history = (await client.get("/api/chat/history", headers=auth(pupil))).json()["messages"]
    assert history[0]["content"] == text


async def test_a_deactivated_student_is_locked_out_of_chat_and_history(client, session, institute, use_provider):
    (pupil,) = await students(session, 1)
    use_provider(Echo())
    assert (await ask(client, pupil, "hi")).status_code == 200
    pupil.is_active = False
    await session.commit()
    assert (await ask(client, pupil, "hi again")).status_code == 401
    assert (await client.get("/api/chat/history", headers=auth(pupil))).status_code == 401


async def test_deleting_a_student_through_the_admin_removes_their_conversation(client, session, institute, use_provider):
    (pupil,) = await students(session, 1)
    admin = await make_user(session, "root", "admin")
    use_provider(Echo())
    await ask(client, pupil, "private question")
    response = await client.delete(f"/api/admin/students/{pupil.id}?confirm={pupil.login_id}", headers=auth(admin))
    assert response.status_code == 204
    assert await session.scalar(select(func.count()).select_from(ChatMessage)) == 0


async def test_chat_content_appears_nowhere_an_admin_or_teacher_can_look(client, session, institute, use_provider):
    (pupil,) = await students(session, 1)
    admin = await make_user(session, "root", "admin")
    teacher = await make_user(session, "teach", "staff")
    use_provider(Echo())
    await ask(client, pupil, "a very private question")
    for viewer in (admin, teacher):
        for path in ("/api/admin/students", "/api/admin/uploads", "/api/me/uploads", "/api/me/assignments"):
            response = await client.get(path, headers=auth(viewer))
            assert "a very private question" not in response.text, path
    assert "a very private question" not in (await client.get("/api/openapi.json")).text


async def test_a_summary_with_a_nul_character_is_cleaned_not_fatal(client, session, institute, use_provider):
    from app.models import ChatState

    (pupil,) = await students(session, 1)
    fake = use_provider(FakeProvider(replies=["fine"]))
    for _ in range(4):
        await ask(client, pupil, "q" * 1900)
    fake.replies = ["sum\x00mary", "answer"]
    assert (await ask(client, pupil, "and now?")).status_code == 200
    state = await session.get(ChatState, pupil.id, populate_existing=True)
    assert state.summary == "summary"
