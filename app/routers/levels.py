from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import Level, Role, Section, User
from app.naming import Name100, natural_key

router = APIRouter(prefix="/api/levels", tags=["structure"])
admin_only = require_roles(Role.admin)
staff_or_admin = require_roles(Role.admin, Role.staff)


class LevelIn(BaseModel):
    name: Name100


class LevelOut(BaseModel):
    id: int
    name: str
    section_count: int


def _query():
    return (
        select(Level.id, Level.name, func.count(Section.id).label("section_count"))
        .outerjoin(Section, Section.level_id == Level.id)
        .group_by(Level.id)
    )


async def _one(session: AsyncSession, level_id: int) -> LevelOut:
    row = (await session.execute(_query().where(Level.id == level_id))).one()
    return LevelOut(id=row.id, name=row.name, section_count=row.section_count)


def _name_taken() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail="A level with that name already exists")


@router.get("", response_model=list[LevelOut])
async def list_levels(
    _: User = Depends(staff_or_admin), session: AsyncSession = Depends(get_session)
) -> list[LevelOut]:
    rows = (await session.execute(_query())).all()
    out = [LevelOut(id=r.id, name=r.name, section_count=r.section_count) for r in rows]
    return sorted(out, key=lambda level: natural_key(level.name))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=LevelOut)
async def create_level(
    body: LevelIn, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> LevelOut:
    level = Level(name=body.name)
    session.add(level)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise _name_taken()
    return await _one(session, level.id)


@router.patch("/{level_id}", response_model=LevelOut)
async def rename_level(
    level_id: int,
    body: LevelIn,
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> LevelOut:
    level = await session.get(Level, level_id)
    if level is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such level")
    level.name = body.name
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise _name_taken()
    return await _one(session, level_id)


@router.delete("/{level_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_level(
    level_id: int, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> Response:
    level = await session.get(Level, level_id)
    if level is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such level")
    in_use = HTTPException(
        status.HTTP_409_CONFLICT,
        detail="This level still has sections. Remove or move them first.",
    )
    if (await _one(session, level_id)).section_count:
        raise in_use
    await session.delete(level)
    try:
        await session.commit()
    except IntegrityError:  # a section was added between the check and the delete
        await session.rollback()
        raise in_use
    return Response(status_code=status.HTTP_204_NO_CONTENT)
