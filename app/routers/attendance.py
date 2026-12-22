import hashlib
from datetime import date

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance_service import build_plan, load_target
from app.db import get_session
from app.deps import require_roles
from app.models import Role, User
from app.student_csv import MAX_BYTES
from app.uploads import read_upload

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
staff_or_admin = require_roles(Role.admin, Role.staff)

MAX_LISTED_ERRORS = 200


class RowErrorOut(BaseModel):
    row: int
    message: str


class PreviewOut(BaseModel):
    file_sha256: str
    format: str
    section_label: str
    subject_label: str
    as_of: date
    total_rows: int
    accepted: int
    skipped: int
    replacing: int  # accepted rows that overwrite older numbers for the same student and subject
    error_count: int
    errors: list[RowErrorOut]  # the first MAX_LISTED_ERRORS only


@router.post("/preview", response_model=PreviewOut)
async def preview_attendance(
    file: UploadFile = File(...),
    section_id: int = Form(...),
    subject_id: int = Form(...),
    as_of: date | None = Form(None),
    user: User = Depends(staff_or_admin),
    session: AsyncSession = Depends(get_session),
) -> PreviewOut:
    """Dry run: shows which rows would be saved and why others would be skipped. Writes nothing."""
    target = await load_target(session, user, section_id, subject_id)
    data = await read_upload(file, MAX_BYTES)
    plan = await build_plan(session, target, as_of, data)
    return PreviewOut(
        file_sha256=hashlib.sha256(data).hexdigest(),
        format=plan.format,
        section_label=target.section_label,
        subject_label=target.subject_label,
        as_of=plan.as_of,
        total_rows=plan.total_rows,
        accepted=len(plan.accepted),
        skipped=len(plan.errors),
        replacing=plan.replacing,
        error_count=len(plan.errors),
        errors=[RowErrorOut(row=e.row, message=e.message) for e in plan.errors[:MAX_LISTED_ERRORS]],
    )
