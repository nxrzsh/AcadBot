from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import Assignment, Attendance, Role, Subject, User
from app.naming import Name100, natural_key

router = APIRouter(prefix="/api/subjects", tags=["structure"])
admin_only = require_roles(Role.admin)
staff_or_admin = require_roles(Role.admin, Role.staff)

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class SubjectCreate(BaseModel):
    name: Name100
    code: Code | None = None


class SubjectPatch(BaseModel):
    name: Name100 | None = None
    code: Code | None = None  # an explicit null clears the code

    @model_validator(mode="after")
    def _name_is_not_nullable(self):
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        return self


class SubjectOut(BaseModel):
    id: int
    name: str
    code: str | None


def _out(subject: Subject) -> SubjectOut:
    return SubjectOut(id=subject.id, name=subject.name, code=subject.code)


def _name_taken() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail="A subject with that name already exists")


@router.get("", response_model=list[SubjectOut])
async def list_subjects(
    _: User = Depends(staff_or_admin), session: AsyncSession = Depends(get_session)
) -> list[SubjectOut]:
    subjects = (await session.execute(select(Subject))).scalars().all()
    return [_out(s) for s in sorted(subjects, key=lambda s: natural_key(s.name))]


@router.post("", status_code=status.HTTP_201_CREATED, response_model=SubjectOut)
async def create_subject(
    body: SubjectCreate, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> SubjectOut:
    subject = Subject(name=body.name, code=body.code)
    session.add(subject)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise _name_taken()
    return _out(subject)


@router.patch("/{subject_id}", response_model=SubjectOut)
async def update_subject(
    subject_id: int,
    body: SubjectPatch,
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> SubjectOut:
    subject = await session.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such subject")
    for field in body.model_fields_set:
        setattr(subject, field, getattr(body, field))
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise _name_taken()
    return _out(subject)


@router.delete("/{subject_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subject(
    subject_id: int, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> Response:
    subject = await session.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such subject")
    in_use = HTTPException(
        status.HTTP_409_CONFLICT,
        detail="This subject is still assigned to teachers. Remove those assignments first.",
    )
    assigned = (
        await session.execute(select(Assignment.id).where(Assignment.subject_id == subject_id).limit(1))
    ).first()
    if assigned:
        raise in_use
    has_attendance = (
        await session.execute(select(Attendance.id).where(Attendance.subject_id == subject_id).limit(1))
    ).first()
    if has_attendance:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="This subject has attendance records, so it cannot be deleted.",
        )
    await session.delete(subject)
    try:
        await session.commit()
    except IntegrityError:  # an assignment or attendance row appeared after the checks
        await session.rollback()
        raise in_use
    return Response(status_code=status.HTTP_204_NO_CONTENT)
