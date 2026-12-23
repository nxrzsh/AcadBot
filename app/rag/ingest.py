"""Reads an uploaded document into searchable passages, and removes documents again.

ingest_document is meant to run in the background after an upload: the upload endpoint answers at
once, and the document's status ("processing", "ready", "failed") tells the uploader how it went.
The slow, CPU-bound part (reading, cutting, embedding) runs in a worker thread with no database
connection held; the result is then saved in one transaction.

"Same file" means the same scope, section and file name (ignoring upper/lower case). When a new
upload of the same file is ready it replaces the older ones; when a newer one is already ready, an
older one that finishes late is the one that gives way. A new upload that fails never replaces
anything. A per-file advisory lock, taken before any row lock, keeps simultaneous uploads of the
same file from deadlocking or both staying live.
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import delete, select, text

from app.db import SessionLocal
from app.models import Chunk, Document, SuggestedQuestion, User
from app.rag.chunk import chunk_pages
from app.rag.embedder import get_embedder
from app.rag.extract import ExtractionError, extract_pages
from app.rag.suggest import suggest_for_document

log = logging.getLogger(__name__)

MAX_CHUNKS_PER_DOCUMENT = 3000
EMBED_BATCH = 64
GENERIC_FAILURE = "Something went wrong while reading this document. Please try uploading it again."

_slots = asyncio.Semaphore(2)  # at most two documents are being read at once


async def remove_document(session, document: Document, *, by: User | None, reason: str) -> None:
    """Takes a document out of search at once. The row stays as a record; the file and text go."""
    document.removed_at = datetime.now(timezone.utc)
    document.removed_reason = reason
    document.removed_by = by.id if by else None
    document.removed_by_name = by.name if by else None
    document.content = None
    document.chunk_count = 0
    await session.execute(delete(Chunk).where(Chunk.document_id == document.id))
    await session.execute(delete(SuggestedQuestion).where(SuggestedQuestion.document_id == document.id))


async def ingest_document(document_id: int) -> None:
    async with _slots:
        try:
            await _ingest(document_id)
        except Exception:
            log.exception("Reading document %s failed", document_id)
            await _fail(document_id, GENERIC_FAILURE)
    await _suggest(document_id)  # after the slot is free: it waits for the AI provider


async def _suggest(document_id: int) -> None:
    """Suggested questions are a bonus: whatever goes wrong, the document stays searchable."""
    try:
        await suggest_for_document(document_id)
    except Exception:
        log.exception("Suggested questions for document %s failed", document_id)


async def ingest_unfinished() -> int:
    """Re-reads documents a restart interrupted. Returns how many it looked at."""
    async with SessionLocal() as session:
        ids = (
            await session.execute(
                select(Document.id)
                .where(Document.status == "processing", Document.removed_at.is_(None))
                .order_by(Document.id)
            )
        ).scalars().all()
    for document_id in ids:
        await ingest_document(document_id)
    return len(ids)


def _file_key(document: Document) -> str:
    return f"{document.scope}:{document.section_id}:{document.file_name.lower()}"


async def _ingest(document_id: int) -> None:
    async with SessionLocal() as session:
        document = await session.get(Document, document_id)
        if document is None or document.removed_at is not None or document.status != "processing" or document.content is None:
            return
        file_format, data, key = document.file_format, document.content, _file_key(document)
    try:
        page_count, drafts, vectors, model = await asyncio.to_thread(_read, file_format, data)
    except ExtractionError as error:
        await _fail(document_id, str(error))
        return
    await _save(document_id, key, page_count, drafts, vectors, model)


def _read(file_format: str, data: bytes):
    pages = extract_pages(file_format, data)
    drafts = chunk_pages(pages)
    if not drafts:
        raise ExtractionError("This document has no usable text.")
    if len(drafts) > MAX_CHUNKS_PER_DOCUMENT:
        raise ExtractionError(f"This document is too long to search (more than {MAX_CHUNKS_PER_DOCUMENT} passages).")
    embedder = get_embedder()
    texts = [d.text for d in drafts]
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH):
        vectors.extend(embedder.embed_documents(texts[start : start + EMBED_BATCH]))
    return len(pages), drafts, vectors, embedder.model_name


async def _save(document_id, key, page_count, drafts, vectors, model) -> None:
    async with SessionLocal() as session, session.begin():
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})
        document = (
            await session.execute(select(Document).where(Document.id == document_id).with_for_update())
        ).scalar_one_or_none()
        if document is None or document.removed_at is not None or document.status != "processing":
            return  # removed while it was being read
        session.add_all(
            Chunk(document_id=document.id, ordinal=d.ordinal, page=d.page, text=d.text, embedding=v, embedding_model=model)
            for d, v in zip(drafts, vectors, strict=True)
        )
        document.status, document.error = "ready", None
        document.chunk_count, document.page_count = len(drafts), page_count
        await session.flush()

        same_file = (
            Document.scope == document.scope,
            Document.section_id.is_not_distinct_from(document.section_id),
            Document.file_name.ilike(document.file_name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_"), escape="\\"),
            Document.removed_at.is_(None),
        )
        newer_is_ready = (
            await session.execute(
                select(Document.id).where(*same_file, Document.id > document.id, Document.status == "ready").limit(1)
            )
        ).first()
        if newer_is_ready:
            await remove_document(session, document, by=None, reason="replaced")
            return
        for older in (await session.execute(select(Document).where(*same_file, Document.id < document.id))).scalars():
            await remove_document(session, older, by=None, reason="replaced")


async def _fail(document_id: int, message: str) -> None:
    async with SessionLocal() as session, session.begin():
        document = (
            await session.execute(select(Document).where(Document.id == document_id).with_for_update())
        ).scalar_one_or_none()
        if document is None or document.removed_at is not None or document.status != "processing":
            return
        document.status, document.error, document.content = "failed", message, None
