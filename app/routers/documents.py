"""Uploading, checking and removing documents that students' answers may draw on.

An upload is answered at once (202) and read in the background; the document's status says how it
went. Staff see and remove only their own uploads, admins any. Someone else's document is reported
as not found, so its existence is not revealed.
"""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import get_institute, require_roles
from app.models import MAX_DOCUMENT_BYTES, Assignment, Document, Institute, Level, Role, Section, Subject, User
from app.permissions import can_upload_to_scope
from app.rag.extract import ExtractionError, detect_format
from app.rag.ingest import ingest_document, remove_document
from app.uploads import clean_file_name, read_upload

router = APIRouter(prefix="/api/documents", tags=["documents"])
staff_or_admin = require_roles(Role.admin, Role.staff)

MEGABYTE = 1024 * 1024
FORM_OVERHEAD = 64 * 1024  # room for the other form fields in the request body
MAX_TITLE = 200


def document_size_limit() -> int:
    """Whole megabytes that fit inside the request-size cap, at most what the database allows."""
    room = (settings.MAX_REQUEST_BYTES - FORM_OVERHEAD) // MEGABYTE * MEGABYTE
    return max(MEGABYTE, min(MAX_DOCUMENT_BYTES, room))


class DocumentOut(BaseModel):
    id: int
    title: str
    file_name: str
    file_format: str
    file_size: int
    scope: str
    section_id: int | None
    section_label: str | None
    subject_id: int | None
    subject_label: str | None
    status: str
    error: str | None
    page_count: int | None
    chunk_count: int
    uploader_name: str
    uploader_title: str | None
    created_at: datetime


class DocumentPage(BaseModel):
    total: int
    items: list[DocumentOut]
    max_file_bytes: int  # so the page can refuse a too-large file before sending it


def _out(document: Document) -> DocumentOut:
    return DocumentOut.model_validate(document, from_attributes=True)


async def _check_section_rights(session: AsyncSession, user: User, section_id: int, subject_id: int | None):
    """Returns (section label, subject label) after checking the section and subject exist and the user may use them."""
    placed = (
        await session.execute(
            select(Level.name, Section.name).join(Level, Level.id == Section.level_id).where(Section.id == section_id)
        )
    ).first()
    if placed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such section")
    subject_label = None
    if subject_id is not None:
        subject_label = (await session.execute(select(Subject.name).where(Subject.id == subject_id))).scalar_one_or_none()
        if subject_label is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such subject")
    if user.role != Role.admin.value:
        query = select(Assignment.id).where(Assignment.staff_id == user.id, Assignment.section_id == section_id)
        if subject_id is not None:
            query = query.where(Assignment.subject_id == subject_id)
        if (await session.execute(query)).first() is None:
            where = "this subject in this section" if subject_id is not None else "this section"
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"You are not assigned to {where}")
    return f"{placed[0]} / {placed[1]}", subject_label


@router.post("", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    scope: Literal["institute", "section"] = Form(...),
    section_id: int | None = Form(None),
    subject_id: int | None = Form(None),
    title: str | None = Form(None),
    user: User = Depends(staff_or_admin),
    institute: Institute | None = Depends(get_institute),
    session: AsyncSession = Depends(get_session),
) -> DocumentOut:
    if institute is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="The institute is not set up yet")
    if scope == "institute" and (section_id is not None or subject_id is not None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="An institute-wide document has no section or subject")
    if scope == "section" and section_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Choose the section this document is for")
    if title is not None and len(title.strip()) > MAX_TITLE:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"The title is longer than {MAX_TITLE} characters")
    if not can_upload_to_scope(user, institute, scope):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail="Institute-wide uploads by teaching staff are switched off. Upload to your own section instead."
        )

    section_label = subject_label = None
    if scope == "section":
        section_label, subject_label = await _check_section_rights(session, user, section_id, subject_id)

    data = await read_upload(file, document_size_limit())
    file_name = clean_file_name(file.filename)
    try:
        file_format = detect_format(file_name, data)
    except ExtractionError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error

    stem = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
    clean_title = " ".join("".join(ch for ch in (title or "") if ch.isprintable()).split()) or stem

    document = Document(
        scope=scope,
        section_id=section_id,
        section_label=section_label,
        subject_id=subject_id,
        subject_label=subject_label,
        title=clean_title,
        file_name=file_name,
        file_format=file_format,
        file_size=len(data),
        content=data,
        uploaded_by=user.id,
        uploader_name=user.name,
        uploader_title=user.title,
    )
    session.add(document)
    await session.commit()
    background.add_task(ingest_document, document.id)
    return _out(document)


async def _visible(session: AsyncSession, user: User, document_id: int) -> Document:
    document = await session.get(Document, document_id)
    mine = document is not None and (user.role == Role.admin.value or document.uploaded_by == user.id)
    if document is None or document.removed_at is not None or not mine:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such document")
    return document


@router.get("", response_model=DocumentPage)
async def my_documents(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(staff_or_admin),
    session: AsyncSession = Depends(get_session),
) -> DocumentPage:
    mine = (Document.uploaded_by == user.id, Document.removed_at.is_(None))
    total = (await session.execute(select(func.count()).select_from(Document).where(*mine))).scalar_one()
    rows = (
        await session.execute(select(Document).where(*mine).order_by(Document.id.desc()).limit(limit).offset(offset))
    ).scalars()
    return DocumentPage(total=total, items=[_out(d) for d in rows], max_file_bytes=document_size_limit())


@router.get("/{document_id}", response_model=DocumentOut)
async def document_status(
    document_id: int, user: User = Depends(staff_or_admin), session: AsyncSession = Depends(get_session)
) -> DocumentOut:
    return _out(await _visible(session, user, document_id))


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: int, user: User = Depends(staff_or_admin), session: AsyncSession = Depends(get_session)
) -> Response:
    document = await _visible(session, user, document_id)
    await remove_document(session, document, by=user, reason="removed")
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
