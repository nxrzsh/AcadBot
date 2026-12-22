"""The list of questions the assistant could not answer, for staff and admins.

Staff see the questions of the sections they teach; admins see all, including the ones whose
section was left out to protect a small group. Nothing here says who asked.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import Assignment, Level, Role, Section, UnansweredQuestion, User

router = APIRouter(prefix="/api/unanswered", tags=["unanswered"])
staff_or_admin = require_roles(Role.admin, Role.staff)


class UnansweredItem(BaseModel):
    id: int
    asked_on: date
    section_id: int | None
    section_label: str | None
    question: str
    times_asked: int


class UnansweredPage(BaseModel):
    total: int
    items: list[UnansweredItem]


def _in_scope(user: User):
    """A condition limiting rows to what this user may see (none for an admin)."""
    if user.role == Role.admin.value:
        return []
    mine = select(Assignment.section_id).where(Assignment.staff_id == user.id)
    return [UnansweredQuestion.section_id.in_(mine)]


@router.get("", response_model=UnansweredPage)
async def list_unanswered(
    section_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(staff_or_admin),
    session: AsyncSession = Depends(get_session),
) -> UnansweredPage:
    conditions = _in_scope(user)
    if section_id is not None:
        conditions.append(UnansweredQuestion.section_id == section_id)
    total = (await session.execute(select(func.count()).select_from(UnansweredQuestion).where(*conditions))).scalar_one()
    rows = await session.execute(
        select(UnansweredQuestion, Level.name, Section.name)
        .join(Section, Section.id == UnansweredQuestion.section_id, isouter=True)
        .join(Level, Level.id == Section.level_id, isouter=True)
        .where(*conditions)
        # Not by id: the order rows were added must not show through.
        .order_by(UnansweredQuestion.times_asked.desc(), UnansweredQuestion.asked_on.desc(), UnansweredQuestion.question)
        .limit(limit)
        .offset(offset)
    )
    items = [
        UnansweredItem(
            id=q.id,
            asked_on=q.asked_on,
            section_id=q.section_id,
            section_label=f"{level} / {section}" if level is not None else None,
            question=q.question,
            times_asked=q.times_asked,
        )
        for q, level, section in rows
    ]
    return UnansweredPage(total=total, items=items)


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
async def dismiss_unanswered(
    question_id: int, user: User = Depends(staff_or_admin), session: AsyncSession = Depends(get_session)
) -> Response:
    result = await session.execute(
        delete(UnansweredQuestion).where(UnansweredQuestion.id == question_id, *_in_scope(user))
    )
    if result.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such question")
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
