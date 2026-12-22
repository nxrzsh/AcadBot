from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import Date, DateTime, Integer, Text, cast, func, literal, null, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import AttendanceUpload, Document, Role, User

router = APIRouter(prefix="/api/admin/uploads", tags=["uploads"])
me_router = APIRouter(prefix="/api/me/uploads", tags=["uploads"])
admin_only = require_roles(Role.admin)
staff_or_admin = require_roles(Role.admin, Role.staff)

Kind = Literal["attendance", "document"]


class UploadItem(BaseModel):
    id: int  # unique within its kind only: an attendance upload and a document can share a number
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
    created_at: datetime
    # Attendance uploads only:
    rows_accepted: int | None = None
    rows_skipped: int | None = None
    as_of_date: date | None = None
    # Documents only:
    title: str | None = None
    scope: str | None = None
    status: str | None = None
    error: str | None = None
    page_count: int | None = None
    chunk_count: int | None = None
    removed_at: datetime | None = None
    removed_by_name: str | None = None
    removed_reason: str | None = None


class UploadPage(BaseModel):
    total: int
    items: list[UploadItem]


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _nothing(sql_type):
    return cast(null(), sql_type)


def _attendance_rows():
    a = AttendanceUpload
    return select(
        literal("attendance").label("kind"),
        a.id.label("id"),
        a.uploaded_by.label("uploader_id"),
        a.uploader_name.label("uploader_name"),
        a.uploader_title.label("uploader_title"),
        a.section_id.label("section_id"),
        a.section_label.label("section_label"),
        a.subject_id.label("subject_id"),
        a.subject_label.label("subject_label"),
        a.file_name.label("file_name"),
        a.file_format.label("file_format"),
        a.file_size.label("file_size"),
        a.created_at.label("created_at"),
        a.rows_accepted.label("rows_accepted"),
        a.rows_skipped.label("rows_skipped"),
        a.as_of_date.label("as_of_date"),
        _nothing(Text).label("title"),
        _nothing(Text).label("scope"),
        _nothing(Text).label("status"),
        _nothing(Text).label("error"),
        _nothing(Integer).label("page_count"),
        _nothing(Integer).label("chunk_count"),
        _nothing(DateTime(timezone=True)).label("removed_at"),
        _nothing(Text).label("removed_by_name"),
        _nothing(Text).label("removed_reason"),
    )


def _document_rows():
    d = Document
    return select(
        literal("document").label("kind"),
        d.id.label("id"),
        d.uploaded_by.label("uploader_id"),
        d.uploader_name.label("uploader_name"),
        d.uploader_title.label("uploader_title"),
        d.section_id.label("section_id"),
        func.coalesce(d.section_label, "Whole institute").label("section_label"),
        d.subject_id.label("subject_id"),
        func.coalesce(d.subject_label, "").label("subject_label"),
        d.file_name.label("file_name"),
        d.file_format.label("file_format"),
        d.file_size.label("file_size"),
        d.created_at.label("created_at"),
        _nothing(Integer).label("rows_accepted"),
        _nothing(Integer).label("rows_skipped"),
        _nothing(Date).label("as_of_date"),
        d.title.label("title"),
        d.scope.label("scope"),
        d.status.label("status"),
        d.error.label("error"),
        d.page_count.label("page_count"),
        d.chunk_count.label("chunk_count"),
        d.removed_at.label("removed_at"),
        d.removed_by_name.label("removed_by_name"),
        d.removed_reason.label("removed_reason"),
    )


def _filtered(query, model, *, uploader_id, section_id, subject_id, since, until):
    """The filters are the same for both kinds, because both tables name these columns alike."""
    if uploader_id is not None:
        query = query.where(model.uploaded_by == uploader_id)
    if section_id is not None:
        query = query.where(model.section_id == section_id)
    if subject_id is not None:
        query = query.where(model.subject_id == subject_id)
    if since is not None:
        query = query.where(model.created_at >= _day_start(since))
    if until is not None:
        query = query.where(model.created_at < _day_start(until + timedelta(days=1)))
    return query


async def _page(
    session: AsyncSession,
    *,
    kind: Kind | None,
    uploader_id: int | None,
    section_id: int | None,
    subject_id: int | None,
    since: date | None,
    until: date | None,
    limit: int,
    offset: int,
) -> UploadPage:
    filters = dict(uploader_id=uploader_id, section_id=section_id, subject_id=subject_id, since=since, until=until)
    parts = []
    if kind in (None, "attendance"):
        parts.append(_filtered(_attendance_rows(), AttendanceUpload, **filters))
    if kind in (None, "document"):
        parts.append(_filtered(_document_rows(), Document, **filters))
    rows = (parts[0] if len(parts) == 1 else union_all(*parts)).subquery()
    total = (await session.execute(select(func.count()).select_from(rows))).scalar_one()
    page = await session.execute(
        select(rows).order_by(rows.c.created_at.desc(), rows.c.kind, rows.c.id.desc()).limit(limit).offset(offset)
    )
    return UploadPage(total=total, items=[UploadItem(**row._mapping) for row in page])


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
    return await _page(
        session, kind=kind, uploader_id=uploader_id, section_id=section_id, subject_id=subject_id,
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
    return await _page(
        session, kind=kind, uploader_id=user.id, section_id=section_id, subject_id=subject_id,
        since=since, until=until, limit=limit, offset=offset,
    )
