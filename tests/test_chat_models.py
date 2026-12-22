import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import ChatMessage, ChatState, User
from tests.helpers import make_user


async def expect_integrity_error(session, *objects):
    session.add_all(objects)
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


@pytest.fixture
async def pupil(session):
    return await make_user(session, "s1", "student")


def message(pupil, seq=1, role="user", content="hello"):
    return ChatMessage(user_id=pupil.id, seq=seq, role=role, content=content)


async def test_a_new_state_starts_empty(session, pupil):
    session.add(ChatState(user_id=pupil.id))
    await session.commit()
    state = await session.get(ChatState, pupil.id)
    assert (state.summary, state.summarized_upto, state.next_seq) == ("", 0, 1)


async def test_messages_are_stored_with_a_timestamp(session, pupil):
    session.add_all([message(pupil, 1), message(pupil, 2, "assistant", "hi")])
    await session.commit()
    rows = (await session.execute(select(ChatMessage).order_by(ChatMessage.seq))).scalars().all()
    assert [(r.seq, r.role) for r in rows] == [(1, "user"), (2, "assistant")]
    assert all(r.created_at is not None for r in rows)


async def test_a_message_number_is_unique_per_student(session, pupil):
    session.add(message(pupil, 1))
    await session.commit()
    await expect_integrity_error(session, message(pupil, 1, "assistant", "again"))


async def test_two_students_can_both_have_message_one(session, pupil):
    other = await make_user(session, "s2", "student")
    session.add_all([message(pupil, 1), message(other, 1)])
    await session.commit()


@pytest.mark.parametrize(
    "change", [{"role": "system"}, {"role": "teacher"}, {"content": ""}, {"content": "x" * 20001}, {"seq": 0}]
)
async def test_bad_messages_are_refused(session, pupil, change):
    fields = {"seq": 1, "role": "user", "content": "hello", **change}
    await expect_integrity_error(session, ChatMessage(user_id=pupil.id, **fields))


@pytest.mark.parametrize("change", [{"next_seq": 0}, {"summarized_upto": -1}])
async def test_bad_state_is_refused(session, pupil, change):
    await expect_integrity_error(session, ChatState(user_id=pupil.id, **change))


async def test_deleting_a_student_removes_their_whole_chat(session, pupil):
    session.add_all([ChatState(user_id=pupil.id), message(pupil, 1)])
    await session.commit()
    await session.delete(await session.get(User, pupil.id))
    await session.commit()
    assert (await session.execute(select(ChatMessage))).scalars().all() == []
    assert (await session.execute(select(ChatState))).scalars().all() == []
