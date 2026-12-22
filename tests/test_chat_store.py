import asyncio

import pytest
from sqlalchemy import func, select

from app import chat_store
from app.db import SessionLocal
from app.models import ChatMessage, ChatState
from tests.helpers import make_user


@pytest.fixture
async def pupil(session):
    return await make_user(session, "s1", "student")


@pytest.fixture
async def other(session):
    return await make_user(session, "s2", "student")


async def add(session, user, role, content):
    seq = await chat_store.append_message(session, user.id, role, content)
    await session.commit()
    return seq


async def test_message_numbers_count_up_from_one(session, pupil):
    assert [await add(session, pupil, "user", "q1"), await add(session, pupil, "assistant", "a1"), await add(session, pupil, "user", "q2")] == [1, 2, 3]
    state = await session.get(ChatState, pupil.id)
    assert state.next_seq == 4


async def test_each_student_has_their_own_numbering(session, pupil, other):
    await add(session, pupil, "user", "hello")
    assert await add(session, other, "user", "hi") == 1


async def test_twenty_simultaneous_messages_get_twenty_different_numbers(session, pupil):
    async def one(i):
        async with SessionLocal() as own:
            seq = await chat_store.append_message(own, pupil.id, "user", f"m{i}")
            await own.commit()
            return seq

    seqs = await asyncio.gather(*(one(i) for i in range(20)))
    assert sorted(seqs) == list(range(1, 21))
    count = (await session.execute(select(func.count()).select_from(ChatMessage))).scalar_one()
    assert count == 20


async def test_context_is_the_summary_plus_messages_from_the_marker_on(session, pupil):
    for i in range(1, 6):
        await add(session, pupil, "user" if i % 2 else "assistant", f"m{i}")
    summary, upto, messages = await chat_store.load_context(session, pupil.id)
    assert (summary, upto) == ("", 0) and [m["seq"] for m in messages] == [1, 2, 3, 4, 5]

    assert await chat_store.save_summary(session, pupil.id, "S", new_upto=4, expected_upto=0) is True
    await session.commit()
    summary, upto, messages = await chat_store.load_context(session, pupil.id)
    assert (summary, upto) == ("S", 4) and [m["seq"] for m in messages] == [4, 5]
    assert set(messages[0]) == {"seq", "role", "content"}


async def test_a_summary_cannot_be_overwritten_by_a_stale_compaction(session, pupil):
    await add(session, pupil, "user", "m1")
    assert await chat_store.save_summary(session, pupil.id, "first", new_upto=3, expected_upto=0) is True
    await session.commit()
    assert await chat_store.save_summary(session, pupil.id, "stale", new_upto=2, expected_upto=0) is False
    assert (await chat_store.load_context(session, pupil.id))[0] == "first"


async def test_context_for_a_student_with_no_chat_is_empty(session, pupil):
    assert await chat_store.load_context(session, pupil.id) == ("", 0, [])


async def test_one_student_never_sees_anothers_messages(session, pupil, other):
    await add(session, pupil, "user", "mine")
    await add(session, other, "user", "theirs")
    assert [m["content"] for m in (await chat_store.load_context(session, pupil.id))[2]] == ["mine"]
    page, _ = await chat_store.page_history(session, other.id, before_seq=None, limit=10)
    assert [m["content"] for m in page] == ["theirs"]


async def test_a_message_can_be_taken_back(session, pupil):
    first = await add(session, pupil, "user", "keep")
    second = await add(session, pupil, "user", "undo me")
    await chat_store.delete_message(session, pupil.id, second)
    await session.commit()
    assert [m["seq"] for m in (await chat_store.load_context(session, pupil.id))[2]] == [first]


async def test_history_pages_run_newest_first_but_read_oldest_first(session, pupil):
    for i in range(1, 26):
        await add(session, pupil, "user" if i % 2 else "assistant", f"m{i}")
    newest, more = await chat_store.page_history(session, pupil.id, before_seq=None, limit=10)
    assert [m["seq"] for m in newest] == list(range(16, 26)) and more is True
    older, more = await chat_store.page_history(session, pupil.id, before_seq=16, limit=10)
    assert [m["seq"] for m in older] == list(range(6, 16)) and more is True
    oldest, more = await chat_store.page_history(session, pupil.id, before_seq=6, limit=10)
    assert [m["seq"] for m in oldest] == list(range(1, 6)) and more is False
    assert set(newest[0]) == {"seq", "role", "content", "created_at"}


async def test_exactly_a_full_page_left_reports_no_more(session, pupil):
    for i in range(1, 11):
        await add(session, pupil, "user", f"m{i}")
    page, more = await chat_store.page_history(session, pupil.id, before_seq=None, limit=10)
    assert len(page) == 10 and more is False


async def test_clearing_removes_the_chat_and_summary_but_only_for_that_student(session, pupil, other):
    await add(session, pupil, "user", "gone")
    await chat_store.save_summary(session, pupil.id, "S", new_upto=1, expected_upto=0)
    await add(session, other, "user", "stays")
    await chat_store.clear(session, pupil.id)
    await session.commit()
    assert await chat_store.load_context(session, pupil.id) == ("", 0, [])
    assert [m["content"] for m in (await chat_store.load_context(session, other.id))[2]] == ["stays"]
    assert await add(session, pupil, "user", "fresh") == 1
