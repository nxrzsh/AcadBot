import hashlib

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import Role, User
from app.student_csv import MAX_BYTES, CsvFileError
from app.student_import import ImportPlan, apply_plan, build_plan

router = APIRouter(prefix="/api/admin/imports", tags=["import"])
admin_only = require_roles(Role.admin)

MAX_LISTED_ERRORS = 200
IMPORT_LOCK_KEY = 7355608  # serialises imports: a second confirm waits, then sees the first one's rows


class RowErrorOut(BaseModel):
    row: int
    message: str


class PreviewOut(BaseModel):
    file_sha256: str
    total_rows: int
    to_create: int
    to_update: int
    levels_to_create: int
    sections_to_create: int
    error_count: int
    errors: list[RowErrorOut]  # the first MAX_LISTED_ERRORS only


class ConfirmOut(BaseModel):
    created: int
    updated: int
    levels_created: int
    sections_created: int


async def read_csv_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB.",
        )
    return data


async def plan_or_422(session: AsyncSession, data: bytes) -> ImportPlan:
    try:
        return await build_plan(session, data)
    except CsvFileError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None


@router.post("/preview", response_model=PreviewOut)
async def preview_import(
    file: UploadFile = File(...),
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> PreviewOut:
    """Dry run: reports what the file would do. Writes nothing."""
    data = await read_csv_upload(file)
    plan = await plan_or_422(session, data)
    return PreviewOut(
        file_sha256=hashlib.sha256(data).hexdigest(),
        total_rows=plan.total_rows,
        to_create=len(plan.creates),
        to_update=len(plan.updates),
        levels_to_create=len(plan.new_levels),
        sections_to_create=len(plan.new_sections),
        error_count=len(plan.errors),
        errors=[RowErrorOut(row=e.row, message=e.message) for e in plan.errors[:MAX_LISTED_ERRORS]],
    )


@router.post("/confirm", response_model=ConfirmOut)
async def confirm_import(
    file: UploadFile = File(...),
    file_sha256: str = Form(...),
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> ConfirmOut:
    """Applies the file, in one transaction, but only if it is byte-for-byte the one previewed."""
    data = await read_csv_upload(file)
    if hashlib.sha256(data).hexdigest() != file_sha256.strip().lower():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="This is not the file that was previewed. Preview it again before confirming.",
        )
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": IMPORT_LOCK_KEY})
    plan = await plan_or_422(session, data)
    if plan.errors:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"The file has {len(plan.errors)} row(s) with errors. Fix them and preview again.",
        )
    try:
        result = await apply_plan(session, plan)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Accounts changed while importing. Preview the file again.",
        ) from None
    return ConfirmOut(**vars(result))
