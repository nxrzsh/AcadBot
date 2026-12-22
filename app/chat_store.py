"""Reading and writing a student's chat. Every function takes the caller's session and leaves
the commit to the caller.

Message numbers are handed out by one UPDATE ... RETURNING on the student's state row, so two
messages sent at once can never get the same number, and no connection has to stay open while
the AI provider thinks (the lock is released at the caller's commit, straight after).
"""
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ChatMessage, ChatState


async def append_message(session: AsyncSession, user_id: int, role: str, content: str) -> int:
    """Stores a message and returns its number. The caller commits."""
    await session.execute(insert(ChatState).values(user_id=user_id).on_conflict_do_nothing())
    taken = (
        await session.execute(
            update(ChatState)
            .where(ChatState.user_id == user_id)
            .values(next_seq=ChatState.next_seq + 1)
            .returning(ChatState.next_seq - 1)
        )
    ).scalar_one()
    session.add(ChatMessage(user_id=user_id, seq=taken, role=role, content=content))
    await session.flush()
    return taken


async def load_context(session: AsyncSession, user_id: int) -> tuple[str, int, list[dict]]:
    """(summary, summarized_upto, messages the model should see verbatim, oldest first)."""
    state = await session.get(ChatState, user_id, populate_existing=True)
    if state is None:
        return "", 0, []
    rows = (
        await session.execute(
            select(ChatMessage.seq, ChatMessage.role, ChatMessage.content)
            .where(ChatMessage.user_id == user_id, ChatMessage.seq >= state.summarized_upto)
            .order_by(ChatMessage.seq)
        )
    ).all()
    messages = [{"seq": r.seq, "role": r.role, "content": r.content} for r in rows]
    return state.summary, state.summarized_upto, messages


async def save_summary(
    session: AsyncSession, user_id: int, summary: str, new_upto: int, expected_upto: int
) -> bool:
    """Stores a new summary only if nobody else compacted since this caller read the context.

    Returns False when someone did; the caller then just keeps the summary that is stored.
    """
    result = await session.execute(
        update(ChatState)
        .where(ChatState.user_id == user_id, ChatState.summarized_upto == expected_upto)
        .values(summary=summary, summarized_upto=new_upto)
    )
    return result.rowcount == 1


async def delete_message(session: AsyncSession, user_id: int, seq: int) -> None:
    await session.execute(
        delete(ChatMessage).where(ChatMessage.user_id == user_id, ChatMessage.seq == seq)
    )


async def page_history(
    session: AsyncSession, user_id: int, before_seq: int | None, limit: int
) -> tuple[list[dict], bool]:
    """One page of the full history (summarised messages included), newest page first,
    each page in reading order. Returns (messages, whether older ones exist)."""
    query = select(ChatMessage).where(ChatMessage.user_id == user_id)
    if before_seq is not None:
        query = query.where(ChatMessage.seq < before_seq)
    rows = (await session.execute(query.order_by(ChatMessage.seq.desc()).limit(limit + 1))).scalars().all()
    more = len(rows) > limit
    page = [
        {"seq": r.seq, "role": r.role, "content": r.content, "created_at": r.created_at}
        for r in reversed(rows[:limit])
    ]
    return page, more


async def clear(session: AsyncSession, user_id: int) -> None:
    """Removes the student's whole chat: messages, summary and numbering."""
    await session.execute(delete(ChatMessage).where(ChatMessage.user_id == user_id))
    await session.execute(delete(ChatState).where(ChatState.user_id == user_id))
