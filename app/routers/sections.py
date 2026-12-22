from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import Assignment, Level, Role, Section, Student, User
from app.naming import Name100, natural_key

router = APIRouter(prefix="/api/sections", tags=["structure"])
admin_only = require_roles(Role.admin)
staff_or_admin = require_roles(Role.admin, Role.staff)


class SectionCreate(BaseModel):
    level_id: int
    name: Name100


class SectionRename(BaseModel):
    name: Name100


class SectionOut(BaseModel):
    id: int
    level_id: int
    level_name: str
    name: str
    student_count: int


def _query():
    students = (
        select(Student.section_id, func.count().label("n")).group_by(Student.section_id).subquery()
    )
    return (
        select(
            Section.id,
            Section.level_id,
            Level.name.label("level_name"),
            Section.name,
            func.coalesce(students.c.n, 0).label("student_count"),
        )
        .join(Level, Level.id == Section.level_id)
        .outerjoin(students, students.c.section_id == Section.id)
    )


def _out(row) -> SectionOut:
    return SectionOut(
        id=row.id,
        level_id=row.level_id,
        level_name=row.level_name,
        name=row.name,
        student_count=row.student_count,
    )


async def _one(session: AsyncSession, section_id: int) -> SectionOut:
    return _out((await session.execute(_query().where(Section.id == section_id))).one())


def _name_taken() -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT, detail="That level already has a section with that name"
    )


@router.get("", response_model=list[SectionOut])
async def list_sections(
    level_id: int | None = None,
    _: User = Depends(staff_or_admin),
    session: AsyncSession = Depends(get_session),
) -> list[SectionOut]:
    query = _query()
    if level_id is not None:
        query = query.where(Section.level_id == level_id)
    out = [_out(r) for r in (await session.execute(query)).all()]
    return sorted(out, key=lambda s: (natural_key(s.level_name), natural_key(s.name)))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=SectionOut)
async def create_section(
    body: SectionCreate, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> SectionOut:
    if await session.get(Level, body.level_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such level")
    section = Section(level_id=body.level_id, name=body.name)
    session.add(section)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise _name_taken()
    return await _one(session, section.id)


@router.patch("/{section_id}", response_model=SectionOut)
async def rename_section(
    section_id: int,
    body: SectionRename,
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> SectionOut:
    section = await session.get(Section, section_id)
    if section is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such section")
    section.name = body.name
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise _name_taken()
    return await _one(session, section_id)


@router.delete("/{section_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_section(
    section_id: int, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> Response:
    section = await session.get(Section, section_id)
    if section is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such section")
    in_use = HTTPException(
        status.HTTP_409_CONFLICT,
        detail="This section still has students or teaching assignments. Remove or move them first.",
    )
    has_students = (await _one(session, section_id)).student_count > 0
    has_assignments = (
        await session.execute(select(Assignment.id).where(Assignment.section_id == section_id).limit(1))
    ).first()
    if has_students or has_assignments:
        raise in_use
    await session.delete(section)
    try:
        await session.commit()
    except IntegrityError:  # something was added between the check and the delete
        await session.rollback()
        raise in_use
    return Response(status_code=status.HTTP_204_NO_CONTENT)
