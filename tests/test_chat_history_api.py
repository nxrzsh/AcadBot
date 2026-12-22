import asyncio

import pytest
from sqlalchemy import func, select

from app import chat_store
from app.models import ChatMessage, ChatState
from tests.helpers import auth, make_institute, make_user


@pytest.fixture
async def world(session):
    await make_institute(session)
    pupil = await make_user(session, "s1", "student")
    friend = await make_user(session, "s2", "student")
    teacher = await make_user(session, "t1", "staff")
    admin = await make_user(session, "a1", "admin")
    return {"pupil": pupil, "friend": friend, "teacher": teacher, "admin": admin}


async def seed(session, user, pairs):
    for i in range(1, pairs + 1):
        await chat_store.append_message(session, user.id, "user", f"q{i}")
        await chat_store.append_message(session, user.id, "assistant", f"a{i}")
    await session.commit()


def history(client, user, **params):
    return client.get("/api/chat/history", params=params, headers=auth(user))


async def test_an_empty_history(client, world):
    response = await history(client, world["pupil"])
    assert response.status_code == 200 and response.json() == {"messages": [], "has_more": False}


async def test_the_newest_messages_come_first_as_a_page_read_oldest_first(client, session, world):
    await seed(session, world["pupil"], 15)  # 30 messages
    first = (await history(client, world["pupil"])).json()
    assert [m["seq"] for m in first["messages"]] == list(range(11, 31)) and first["has_more"] is True
    assert set(first["messages"][0]) == {"seq", "role", "content", "sources", "created_at"}
    older = (await history(client, world["pupil"], before=11)).json()
    assert [m["seq"] for m in older["messages"]] == list(range(1, 11)) and older["has_more"] is False


async def test_the_page_size_is_adjustable_and_bounded(client, session, world):
    await seed(session, world["pupil"], 3)
    assert len((await history(client, world["pupil"], limit=4)).json()["messages"]) == 4
    for bad in (0, 51, -1):
        assert (await history(client, world["pupil"], limit=bad)).status_code == 422
    assert (await history(client, world["pupil"], before=0)).status_code == 422


async def test_history_includes_messages_already_folded_into_the_summary(client, session, world):
    await seed(session, world["pupil"], 5)
    await chat_store.save_summary(session, world["pupil"].id, "S", new_upto=9, expected_upto=0)
    await session.commit()
    assert len((await history(client, world["pupil"])).json()["messages"]) == 10


async def test_nobody_can_read_anothers_history(client, session, world):
    await seed(session, world["pupil"], 2)
    assert (await history(client, world["friend"])).json()["messages"] == []
    assert (await history(client, world["teacher"])).status_code == 403
    assert (await history(client, world["admin"])).status_code == 403
    assert (await client.get("/api/chat/history")).status_code == 401


async def test_there_is_no_way_to_ask_for_a_different_students_messages(client, session, world):
    await seed(session, world["pupil"], 1)
    for params in ({"user_id": world["pupil"].id}, {"student": "s1"}):
        assert (await history(client, world["friend"], **params)).json()["messages"] == []


async def test_clearing_removes_everything_for_that_student_only(client, session, world):
    await seed(session, world["pupil"], 3)
    await seed(session, world["friend"], 2)
    response = await client.delete("/api/chat/history", headers=auth(world["pupil"]))
    assert response.status_code == 204
    assert (await history(client, world["pupil"])).json()["messages"] == []
    assert len((await history(client, world["friend"])).json()["messages"]) == 4
    assert await session.scalar(select(func.count()).select_from(ChatState).where(ChatState.user_id == world["pupil"].id)) == 0


async def test_clearing_an_empty_chat_is_fine(client, world):
    assert (await client.delete("/api/chat/history", headers=auth(world["pupil"]))).status_code == 204


async def test_only_students_can_clear(client, session, world):
    await seed(session, world["pupil"], 1)
    for user in (world["teacher"], world["admin"]):
        assert (await client.delete("/api/chat/history", headers=auth(user))).status_code == 403
    assert (await client.delete("/api/chat/history")).status_code == 401
    assert await session.scalar(select(func.count()).select_from(ChatMessage)) == 2


async def test_a_clear_after_a_summary_starts_a_genuinely_fresh_chat(client, session, world, provider):
    await seed(session, world["pupil"], 5)
    await chat_store.save_summary(session, world["pupil"].id, "old summary", new_upto=5, expected_upto=0)
    await session.commit()
    await client.delete("/api/chat/history", headers=auth(world["pupil"]))
    response = await client.post("/api/chat", json={"message": "hello"}, headers=auth(world["pupil"]))
    assert response.json()["question_seq"] == 1
    assert "old summary" not in provider.calls[0][0] and len(provider.calls[0][1]) == 1


async def test_clearing_while_a_question_is_being_answered_is_refused(client, session, world, provider):
    provider.delay = 0.3
    ask = client.post("/api/chat", json={"message": "hello"}, headers=auth(world["pupil"]))
    clear = _clear_soon(client, world["pupil"])
    answered, cleared = await asyncio.gather(ask, clear)
    assert (answered.status_code, cleared.status_code) == (200, 409)
    assert len((await history(client, world["pupil"])).json()["messages"]) == 2


async def _clear_soon(client, user):
    await asyncio.sleep(0.1)
    return await client.delete("/api/chat/history", headers=auth(user))
