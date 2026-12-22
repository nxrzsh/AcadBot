import hashlib
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance_service import build_plan, load_target
from app.db import get_session
from app.deps import require_roles
from app.models import Attendance, AttendanceUpload, Role, User
from app.student_csv import MAX_BYTES
from app.uploads import read_upload

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
staff_or_admin = require_roles(Role.admin, Role.staff)

MAX_LISTED_ERRORS = 200
UPSERT_CHUNK = 500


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


class ConfirmOut(BaseModel):
    upload_id: int
    saved: int
    skipped: int
    replaced: int


def _clean_file_name(name: str | None) -> str:
    """The name is shown in the admin overview, so keep it short, printable and path-free."""
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    return "".join(ch for ch in base if ch.isprintable())[:200] or "upload"


@router.post("/confirm", response_model=ConfirmOut)
async def confirm_attendance(
    file: UploadFile = File(...),
    file_sha256: str = Form(...),
    section_id: int = Form(...),
    subject_id: int = Form(...),
    as_of: date | None = Form(None),
    user: User = Depends(staff_or_admin),
    session: AsyncSession = Depends(get_session),
) -> ConfirmOut:
    """Saves the accepted rows of the previewed file and records who uploaded it."""
    target = await load_target(session, user, section_id, subject_id)
    data = await read_upload(file, MAX_BYTES)
    if hashlib.sha256(data).hexdigest() != file_sha256.strip().lower():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="This is not the file that was previewed. Preview it again before confirming.",
        )
    plan = await build_plan(session, target, as_of, data)  # checked again: students may have moved
    if not plan.accepted:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The file has no valid rows to save."
        )

    audit = AttendanceUpload(
        uploaded_by=user.id,
        uploader_name=user.name,
        uploader_title=user.title,
        section_id=target.section_id,
        section_label=target.section_label,
        subject_id=target.subject_id,
        subject_label=target.subject_label,
        file_name=_clean_file_name(file.filename),
        file_format=plan.format,
        file_size=len(data),
        rows_accepted=len(plan.accepted),
        rows_skipped=len(plan.errors),
        as_of_date=plan.as_of,
    )
    session.add(audit)
    await session.flush()

    # Always in student order, so two uploads running at once take their row locks the same way.
    ordered = sorted(plan.accepted, key=lambda pair: pair[1])
    for start in range(0, len(ordered), UPSERT_CHUNK):
        values = [
            {
                "student_id": student_id,
                "subject_id": target.subject_id,
                "classes_held": row.held,
                "classes_attended": row.attended,
                "as_of_date": plan.as_of,
                "upload_id": audit.id,
            }
            for row, student_id in ordered[start : start + UPSERT_CHUNK]
        ]
        statement = insert(Attendance).values(values)
        await session.execute(
            statement.on_conflict_do_update(
                constraint="attendance_student_subject_key",
                set_={
                    "classes_held": statement.excluded.classes_held,
                    "classes_attended": statement.excluded.classes_attended,
                    "as_of_date": statement.excluded.as_of_date,
                    "upload_id": statement.excluded.upload_id,
                },
            )
        )
    await session.commit()
    return ConfirmOut(
        upload_id=audit.id, saved=len(plan.accepted), skipped=len(plan.errors), replaced=plan.replacing
    )
