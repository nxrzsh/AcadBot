"""The student chat: one question in, one answer out.

Nothing is stored until the provider has answered, so a failed call leaves no trace and the
student just asks again. No database connection is held while the provider thinks: the session is
committed (which releases the connection) right after the facts have been read.
"""
import logging
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from datetime import datetime

from pydantic import BaseModel, StringConstraints, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app import chat_store
from app.attendance_view import load_attendance_view
from app.chat_guard import ChatBusy, ChatRateLimited
from app.chat_prompt import build_system_prompt
from app.db import get_session
from app.deps import require_roles
from app.history import compact
from app.llm.base import LLMProvider, ProviderError
from app.models import MAX_MESSAGE_CHARS, Institute, Role, User
from app.rag.answer import Source, check_reply
from app.rag.retrieve import Passage, find_passages
from app.rag.reuse import StoredAnswer, find_stored_answer, offered_questions
from app.rag.unanswered import record_unanswered
from app.routers.ai_settings import get_active_provider
from app.section_view import load_section_view

logger = logging.getLogger("acadbot.chat")
router = APIRouter(prefix="/api/chat", tags=["chat"])
student_only = require_roles(Role.student)

MAX_QUESTION_CHARS = 2000
FAILURE_TEXT = "The assistant could not answer right now. Please try again in a little while."

SUMMARY_INSTRUCTIONS = (
    "Summarise this conversation between a student and a study assistant in under 150 words. "
    "Keep what the student asked about and any facts they stated. Do not add anything new."
)


class ChatIn(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)]

    @field_validator("message", mode="before")
    @classmethod
    def _no_nul(cls, value):
        # Postgres cannot store a NUL character; it would fail only after the provider was paid.
        return value.replace("\x00", "") if isinstance(value, str) else value


class ChatOut(BaseModel):
    reply: str
    question_seq: int
    reply_seq: int
    sources: list[Source] = []


class HistoryMessage(BaseModel):
    seq: int
    role: str
    content: str
    sources: list[Source] = []
    created_at: datetime


class HistoryOut(BaseModel):
    messages: list[HistoryMessage]
    has_more: bool


def _failed() -> HTTPException:
    return HTTPException(status.HTTP_502_BAD_GATEWAY, detail=FAILURE_TEXT)


async def _summarise(provider: LLMProvider, previous: str, batch: list[dict]) -> str:
    transcript = "\n".join(
        f"{'Student' if m['role'] == 'user' else 'Assistant'}: {m['content']}" for m in batch
    )
    text = (f"Summary so far:\n{previous}\n\n" if previous else "") + f"Messages to add:\n{transcript}"
    answer = await provider.complete(SUMMARY_INSTRUCTIONS, [{"role": "user", "content": text}], max_tokens=300)
    summary = answer.replace("\x00", "").strip()
    if not summary:
        raise ProviderError("The AI provider returned an empty summary")
    return summary


@router.post("", response_model=ChatOut)
async def ask(
    body: ChatIn,
    request: Request,
    user: User = Depends(student_only),
    session: AsyncSession = Depends(get_session),
    provider: LLMProvider | None = Depends(get_active_provider),
) -> ChatOut:
    if provider is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The assistant has not been set up yet. Please ask your administrator.",
        )
    guard = request.app.state.chat_guard
    try:
        guard.begin(user.id)
    except ChatBusy:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Your last question is still being answered.") from None
    except ChatRateLimited as limited:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You are sending questions too quickly. Please wait a moment.",
            headers={"Retry-After": str(limited.retry_after)},
        ) from None
    try:
        return await _answer(body.message, user.id, session, provider)
    finally:
        guard.end(user.id)


async def _answer(question: str, user_id: int, session: AsyncSession, provider: LLMProvider) -> ChatOut:
    institute = await session.get(Institute, 1)
    if institute is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="not_configured")
    section = await load_section_view(session, user_id)
    stored = await _stored_answer(session, question, section)
    if stored is not None:
        # Same or close to a question a document was already asked about: no provider call needed.
        question_seq = await chat_store.append_message(session, user_id, "user", question)
        reply_seq = await chat_store.append_message(session, user_id, "assistant", stored.answer, sources=stored.sources)
        await session.commit()
        return ChatOut(
            reply=stored.answer, question_seq=question_seq, reply_seq=reply_seq, sources=[Source(**s) for s in stored.sources]
        )
    attendance = await load_attendance_view(session, user_id)
    summary, summarized_upto, history = await chat_store.load_context(session, user_id)
    passages = await _find_passages(session, question, section, history)
    await session.commit()  # nothing more to read: give the connection back before the slow call

    try:
        async def summarise(previous: str, batch: list[dict]) -> str:
            return await _summarise(provider, previous, batch)

        summary_now, kept, changed = await compact(summary, history, summarise)
        if changed:
            # False when another request compacted first; this answer can still use its own summary.
            await chat_store.save_summary(
                session, user_id, summary_now, new_upto=kept[0]["seq"], expected_upto=summarized_upto
            )
            await session.commit()
        system = build_system_prompt(institute, section, attendance, date.today(), summary=summary_now, passages=passages)
        messages = [{"role": m["role"], "content": m["content"]} for m in kept]
        messages.append({"role": "user", "content": question})
        reply = (await provider.complete(system, messages)).replace("\x00", "").strip()
    except ProviderError as exc:
        logger.warning("AI provider failed: %s", exc)  # messages never carry the key or the response body
        raise _failed() from None
    if not reply:
        logger.warning("AI provider returned an empty answer")
        raise _failed()

    checked = check_reply(reply, passages)
    reply = checked.reply[:MAX_MESSAGE_CHARS]
    question_seq = await chat_store.append_message(session, user_id, "user", question)
    reply_seq = await chat_store.append_message(
        session, user_id, "assistant", reply, sources=[s.model_dump() for s in checked.sources] or None
    )
    if checked.unanswered:
        # Given only the section and the question, never the student, so it cannot be traced back.
        await record_unanswered(session, section.section.id if section else None, question)
    await session.commit()
    return ChatOut(reply=reply, question_seq=question_seq, reply_seq=reply_seq, sources=checked.sources)


async def _stored_answer(session: AsyncSession, question: str, section) -> StoredAnswer | None:
    """A stored answer for this question, if there is one. A failed look-up only means the
    provider is asked as usual."""
    try:
        async with session.begin_nested():  # a savepoint: a failed look-up undoes only itself
            return await find_stored_answer(session, question=question, section_id=section.section.id if section else None)
    except Exception:
        logger.warning("Looking for a stored answer failed; asking the AI provider", exc_info=True)
        return None


async def _find_passages(session: AsyncSession, question: str, section, history: list[dict]) -> list[Passage]:
    """Document passages for this question. If searching fails, the chat carries on without them:
    attendance and teacher questions do not need documents."""
    previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), None)
    try:
        async with session.begin_nested():  # a savepoint: a failed search undoes only itself
            return await find_passages(
                session, question=question, section_id=section.section.id if section else None, previous_question=previous
            )
    except Exception:
        logger.warning("Document search failed; answering without documents", exc_info=True)
        return []


class SuggestionsOut(BaseModel):
    questions: list[str]


@router.get("/suggestions", response_model=SuggestionsOut)
async def suggested_questions(
    user: User = Depends(student_only), session: AsyncSession = Depends(get_session)
) -> SuggestionsOut:
    """Questions the student's documents can answer, to show as things to ask. Never an error: a
    failed look-up just means there is nothing to suggest."""
    try:
        section = await load_section_view(session, user.id)
        async with session.begin_nested():
            questions = await offered_questions(session, section_id=section.section.id if section else None)
    except Exception:
        logger.warning("Looking for suggested questions failed", exc_info=True)
        questions = []
    return SuggestionsOut(questions=questions)


@router.get("/history", response_model=HistoryOut)
async def read_history(
    before: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    user: User = Depends(student_only),
    session: AsyncSession = Depends(get_session),
) -> HistoryOut:
    """The student's own messages, newest page first (pass the oldest seq you have as `before`)."""
    messages, has_more = await chat_store.page_history(session, user.id, before_seq=before, limit=limit)
    return HistoryOut(messages=messages, has_more=has_more)


@router.delete("/history", status_code=status.HTTP_204_NO_CONTENT)
async def clear_history(
    request: Request,
    user: User = Depends(student_only),
    session: AsyncSession = Depends(get_session),
) -> Response:
    if request.app.state.chat_guard.is_busy(user.id):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Your last question is still being answered.")
    await chat_store.clear(session, user.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
