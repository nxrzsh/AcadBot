from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import AttendanceUpload, Role, User

router = APIRouter(prefix="/api/admin/uploads", tags=["uploads"])
me_router = APIRouter(prefix="/api/me/uploads", tags=["uploads"])
admin_only = require_roles(Role.admin)
staff_or_admin = require_roles(Role.admin, Role.staff)

Kind = Literal["attendance", "document"]


class UploadItem(BaseModel):
    id: int
    kind: str
    uploader_id: int | None  # None once the account has been deleted; the name below is kept
    uploader_name: str
    uploader_title: str | None
    section_id: int | None
    section_label: str
    subject_id: int | None
    subject_label: str
    file_name: str
    file_format: str
    file_size: int
    rows_accepted: int
    rows_skipped: int
    as_of_date: date
    created_at: datetime


class UploadPage(BaseModel):
    total: int
    items: list[UploadItem]


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


async def _page(
    session: AsyncSession,
    query: Select,
    *,
    kind: Kind | None,
    section_id: int | None,
    subject_id: int | None,
    since: date | None,
    until: date | None,
    limit: int,
    offset: int,
) -> UploadPage:
    if kind == "document":  # documents arrive in phase 2; nothing to list yet
        return UploadPage(total=0, items=[])
    if section_id is not None:
        query = query.where(AttendanceUpload.section_id == section_id)
    if subject_id is not None:
        query = query.where(AttendanceUpload.subject_id == subject_id)
    if since is not None:
        query = query.where(AttendanceUpload.created_at >= _day_start(since))
    if until is not None:
        query = query.where(AttendanceUpload.created_at < _day_start(until + timedelta(days=1)))
    total = (await session.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    rows = (
        await session.execute(
            query.order_by(AttendanceUpload.created_at.desc(), AttendanceUpload.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars()
    items = [
        UploadItem(kind="attendance", uploader_id=r.uploaded_by, **{
            field: getattr(r, field)
            for field in (
                "id", "uploader_name", "uploader_title", "section_id", "section_label", "subject_id",
                "subject_label", "file_name", "file_format", "file_size", "rows_accepted",
                "rows_skipped", "as_of_date", "created_at",
            )
        })
        for r in rows
    ]
    return UploadPage(total=total, items=items)


@router.get("", response_model=UploadPage)
async def all_uploads(
    uploader_id: int | None = None,
    section_id: int | None = None,
    subject_id: int | None = None,
    since: date | None = None,
    until: date | None = None,
    kind: Kind | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> UploadPage:
    """Everything uploaded, by anyone: who, what, for which section and subject, and when."""
    query = select(AttendanceUpload)
    if uploader_id is not None:
        query = query.where(AttendanceUpload.uploaded_by == uploader_id)
    return await _page(
        session, query, kind=kind, section_id=section_id, subject_id=subject_id,
        since=since, until=until, limit=limit, offset=offset,
    )


@me_router.get("", response_model=UploadPage)
async def my_uploads(
    section_id: int | None = None,
    subject_id: int | None = None,
    since: date | None = None,
    until: date | None = None,
    kind: Kind | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(staff_or_admin),
    session: AsyncSession = Depends(get_session),
) -> UploadPage:
    """The caller's own uploads. Staff never see other people's."""
    query = select(AttendanceUpload).where(AttendanceUpload.uploaded_by == user.id)
    return await _page(
        session, query, kind=kind, section_id=section_id, subject_id=subject_id,
        since=since, until=until, limit=limit, offset=offset,
    )
