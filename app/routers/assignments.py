from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import Assignment, Level, Role, Section, Subject, User
from app.naming import natural_key

router = APIRouter(prefix="/api/assignments", tags=["structure"])
me_router = APIRouter(prefix="/api/me/assignments", tags=["structure"])
admin_only = require_roles(Role.admin)
staff_only = require_roles(Role.staff)

# Most assignments one request may create (sections x subjects), so a slip cannot flood the table.
MAX_BULK = 500


class AssignmentIn(BaseModel):
    staff_id: int
    section_id: int
    subject_id: int


class AssignmentOut(BaseModel):
    id: int
    staff_id: int
    staff_name: str
    staff_title: str | None
    level_id: int
    level_name: str
    section_id: int
    section_name: str
    subject_id: int
    subject_name: str


def _query():
    return (
        select(
            Assignment.id,
            Assignment.staff_id,
            User.name.label("staff_name"),
            User.title.label("staff_title"),
            Level.id.label("level_id"),
            Level.name.label("level_name"),
            Assignment.section_id,
            Section.name.label("section_name"),
            Assignment.subject_id,
            Subject.name.label("subject_name"),
        )
        .join(User, User.id == Assignment.staff_id)
        .join(Section, Section.id == Assignment.section_id)
        .join(Level, Level.id == Section.level_id)
        .join(Subject, Subject.id == Assignment.subject_id)
    )


def _out(row) -> AssignmentOut:
    return AssignmentOut(**row._mapping)


def _sorted(rows) -> list[AssignmentOut]:
    return sorted(
        (_out(r) for r in rows),
        key=lambda a: (
            natural_key(a.level_name),
            natural_key(a.section_name),
            natural_key(a.subject_name),
            natural_key(a.staff_name),
        ),
    )


@router.get("", response_model=list[AssignmentOut])
async def list_assignments(
    staff_id: int | None = None,
    section_id: int | None = None,
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> list[AssignmentOut]:
    query = _query()
    if staff_id is not None:
        query = query.where(Assignment.staff_id == staff_id)
    if section_id is not None:
        query = query.where(Assignment.section_id == section_id)
    return _sorted((await session.execute(query)).all())


@router.post("", status_code=status.HTTP_201_CREATED, response_model=AssignmentOut)
async def create_assignment(
    body: AssignmentIn, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> AssignmentOut:
    person = await session.get(User, body.staff_id)
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such staff member")
    if person.role != Role.staff.value or not person.is_active:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only active staff accounts can be assigned to a section",
        )
    if await session.get(Section, body.section_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such section")
    if await session.get(Subject, body.subject_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such subject")
    assignment = Assignment(**body.model_dump())
    session.add(assignment)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="That assignment already exists")
    row = (await session.execute(_query().where(Assignment.id == assignment.id))).one()
    return _out(row)


class BulkIn(BaseModel):
    staff_id: int
    section_ids: list[int] = Field(min_length=1)
    subject_ids: list[int] = Field(min_length=1)


class BulkOut(BaseModel):
    created: int
    already_existed: int


@router.post("/bulk", status_code=status.HTTP_201_CREATED, response_model=BulkOut)
async def create_assignments(
    body: BulkIn, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> BulkOut:
    """One teacher, every chosen section with every chosen subject. All or nothing: an unknown id
    refuses the whole request. Pairs that already exist are skipped and counted, not an error."""
    section_ids, subject_ids = sorted(set(body.section_ids)), sorted(set(body.subject_ids))
    wanted = len(section_ids) * len(subject_ids)
    if wanted > MAX_BULK:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"That is {wanted} assignments at once; the most is {MAX_BULK}. Do it in smaller steps.",
        )
    person = await session.get(User, body.staff_id)
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such staff member")
    if person.role != Role.staff.value or not person.is_active:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only active staff accounts can be assigned to a section",
        )
    found_sections = (await session.execute(select(Section.id).where(Section.id.in_(section_ids)))).scalars().all()
    if len(found_sections) != len(section_ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such section")
    found_subjects = (await session.execute(select(Subject.id).where(Subject.id.in_(subject_ids)))).scalars().all()
    if len(found_subjects) != len(subject_ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such subject")
    # ON CONFLICT DO NOTHING makes two requests at once safe: each pair is created exactly once.
    insert = pg_insert(Assignment).values(
        [{"staff_id": body.staff_id, "section_id": s, "subject_id": j} for s in section_ids for j in subject_ids]
    )
    created = (await session.execute(insert.on_conflict_do_nothing().returning(Assignment.id))).scalars().all()
    await session.commit()
    return BulkOut(created=len(created), already_existed=wanted - len(created))


@router.delete("/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_assignment(
    assignment_id: int, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> Response:
    assignment = await session.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such assignment")
    await session.delete(assignment)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@me_router.get("", response_model=list[AssignmentOut])
async def my_assignments(
    user: User = Depends(staff_only), session: AsyncSession = Depends(get_session)
) -> list[AssignmentOut]:
    rows = (await session.execute(_query().where(Assignment.staff_id == user.id))).all()
    return _sorted(rows)
