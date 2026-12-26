from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import Level, Role, Section, Student, User

router = APIRouter(prefix="/api/admin/students", tags=["students"])
admin_only = require_roles(Role.admin)


class StudentOut(BaseModel):
    id: int
    login_id: str
    name: str
    is_active: bool
    level_id: int
    level_name: str
    section_id: int
    section_name: str


class StudentPage(BaseModel):
    total: int
    items: list[StudentOut]


def _base():
    return (
        select(
            User.id,
            User.login_id,
            User.name,
            User.is_active,
            Level.id.label("level_id"),
            Level.name.label("level_name"),
            Section.id.label("section_id"),
            Section.name.label("section_name"),
        )
        .join(Student, Student.user_id == User.id)
        .join(Section, Section.id == Student.section_id)
        .join(Level, Level.id == Section.level_id)
    )


@router.get("", response_model=StudentPage)
async def list_students(
    level_id: int | None = None,
    section_id: int | None = None,
    q: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> StudentPage:
    query = _base()
    if level_id is not None:
        query = query.where(Level.id == level_id)
    if section_id is not None:
        query = query.where(Section.id == section_id)
    if q:
        query = query.where(User.name.icontains(q, autoescape=True) | User.login_id.icontains(q, autoescape=True))
    total = (await session.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    rows = (
        await session.execute(query.order_by(func.lower(User.login_id), User.id).limit(limit).offset(offset))
    ).all()
    return StudentPage(total=total, items=[StudentOut(**r._mapping) for r in rows])


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_student(
    user_id: int,
    confirm: str = Query(..., description="The student's ID, typed again to confirm"),
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Permanently deletes the student's account and everything stored about them."""
    user = await session.get(User, user_id)
    if user is None or user.role != Role.student.value:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such student")
    if confirm.strip().lower() != user.login_id.strip().lower():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Type the student's ID in confirm to delete them. This cannot be undone.",
        )
    await session.delete(user)  # rows that belong to the student go with them (ON DELETE CASCADE)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
