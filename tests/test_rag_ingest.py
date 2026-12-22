import asyncio

import pytest
from fpdf import FPDF
from sqlalchemy import func, select

from app.models import Chunk, Document, Level, Section
from app.rag import ingest
from app.rag.embedder import HashingEmbedder, set_embedder
from app.rag.ingest import ingest_document, ingest_unfinished, remove_document
from tests.helpers import make_document, make_user


def pdf_bytes(pages):
    pdf = FPDF()
    for text in pages:
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        if text:
            pdf.multi_cell(0, 8, text)
    return bytes(pdf.output())


LONG = " ".join(f"Rule {i} says that students must follow the procedure number {i} carefully." for i in range(80))


@pytest.fixture
async def teacher(session):
    return await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")


async def reload(session, document):
    await session.refresh(document)
    return document


async def chunks_of(session, document):
    rows = await session.execute(select(Chunk).where(Chunk.document_id == document.id).order_by(Chunk.ordinal))
    return list(rows.scalars())


async def test_a_text_document_becomes_searchable(session, teacher):
    doc = await make_document(session, teacher, LONG.encode(), "rules.txt")
    await ingest_document(doc.id)
    doc = await reload(session, doc)
    rows = await chunks_of(session, doc)
    assert (doc.status, doc.error, doc.chunk_count, doc.page_count) == ("ready", None, len(rows), 1)
    assert len(rows) > 2 and [r.ordinal for r in rows] == list(range(len(rows)))
    assert {r.embedding_model for r in rows} == {HashingEmbedder.model_name}
    assert all(len(r.embedding) == 384 for r in rows)


async def test_pdf_chunks_remember_their_page(session, teacher):
    doc = await make_document(session, teacher, pdf_bytes(["Library opens at nine.", "Exams start in March."]), "notice.pdf")
    await ingest_document(doc.id)
    rows = await chunks_of(session, await reload(session, doc))
    assert [(r.page, "Library" in r.text) for r in rows] == [(1, True), (2, False)]
    assert (await reload(session, doc)).page_count == 2


async def test_a_scanned_pdf_fails_with_a_helpful_message_and_keeps_nothing(session, teacher):
    doc = await make_document(session, teacher, pdf_bytes(["", ""]), "scan.pdf")
    await ingest_document(doc.id)
    doc = await reload(session, doc)
    assert doc.status == "failed" and "scanned" in doc.error
    assert doc.content is None and await chunks_of(session, doc) == []


async def test_a_crash_is_hidden_from_the_uploader(session, teacher):
    class Broken(HashingEmbedder):
        def embed_documents(self, texts):
            raise RuntimeError("boom: secret internal detail")

    set_embedder(Broken())
    doc = await make_document(session, teacher, b"Some perfectly fine text here.", "ok.txt")
    await ingest_document(doc.id)
    doc = await reload(session, doc)
    assert doc.status == "failed" and "boom" not in doc.error and "secret" not in doc.error
    assert "try" in doc.error.lower() and await chunks_of(session, doc) == []


async def test_a_document_with_too_many_passages_is_refused(session, teacher, monkeypatch):
    monkeypatch.setattr(ingest, "MAX_CHUNKS_PER_DOCUMENT", 2)
    doc = await make_document(session, teacher, LONG.encode(), "big.txt")
    await ingest_document(doc.id)
    doc = await reload(session, doc)
    assert doc.status == "failed" and "too long" in doc.error


async def test_text_with_nothing_usable_in_it_fails(session, teacher):
    doc = await make_document(session, teacher, b"12", "tiny.txt")
    await ingest_document(doc.id)
    doc = await reload(session, doc)
    assert doc.status == "failed" and "no usable text" in doc.error


async def test_a_document_removed_before_it_is_read_stays_empty(session, teacher):
    doc = await make_document(session, teacher, LONG.encode(), "gone.txt")
    await remove_document(session, doc, by=teacher, reason="removed")
    await session.commit()
    await ingest_document(doc.id)
    doc = await reload(session, doc)
    assert doc.status == "processing" and await chunks_of(session, doc) == []


async def test_removing_a_document_forgets_its_text_and_file_but_keeps_the_record(session, teacher):
    doc = await make_document(session, teacher, LONG.encode(), "rules.txt")
    await ingest_document(doc.id)
    await remove_document(session, await reload(session, doc), by=teacher, reason="removed")
    await session.commit()
    doc = await reload(session, doc)
    assert (doc.removed_reason, doc.removed_by, doc.removed_by_name, doc.content, doc.chunk_count) == ("removed", teacher.id, "Dr Rao", None, 0)
    assert doc.removed_at is not None and await chunks_of(session, doc) == []


async def test_a_new_upload_of_the_same_file_replaces_the_old_one(session, teacher):
    old = await make_document(session, teacher, b"Library opens at nine in the morning.", "Rules.txt")
    await ingest_document(old.id)
    new = await make_document(session, teacher, b"Library opens at eight in the morning.", "rules.TXT")
    await ingest_document(new.id)
    old, new = await reload(session, old), await reload(session, new)
    assert (old.removed_reason, old.content, old.chunk_count) == ("replaced", None, 0) and await chunks_of(session, old) == []
    assert new.removed_at is None and new.status == "ready" and len(await chunks_of(session, new)) == 1


async def test_different_names_or_different_places_do_not_replace_each_other(session, teacher):
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    sec_a, sec_b = Section(level_id=level.id, name="A"), Section(level_id=level.id, name="B")
    session.add_all([sec_a, sec_b])
    await session.commit()
    docs = [
        await make_document(session, teacher, b"Library opens at nine.", "rules.txt"),
        await make_document(session, teacher, b"Library opens at nine.", "other.txt"),
        await make_document(session, teacher, b"Library opens at nine.", "rules.txt", scope="section", section_id=sec_a.id),
        await make_document(session, teacher, b"Library opens at nine.", "rules.txt", scope="section", section_id=sec_b.id),
    ]
    for doc in docs:
        await ingest_document(doc.id)
    assert [(await reload(session, d)).removed_at for d in docs] == [None] * 4


async def test_if_the_newer_upload_finishes_first_the_older_one_does_not_win(session, teacher):
    old = await make_document(session, teacher, b"Old text about the library hours.", "rules.txt")
    new = await make_document(session, teacher, b"New text about the library hours.", "rules.txt")
    await ingest_document(new.id)
    await ingest_document(old.id)
    old, new = await reload(session, old), await reload(session, new)
    assert old.removed_reason == "replaced" and await chunks_of(session, old) == []
    assert new.removed_at is None and len(await chunks_of(session, new)) == 1


async def test_two_identical_uploads_at_once_leave_exactly_one_live(session, teacher):
    first = await make_document(session, teacher, b"Library hours are nine to six.", "rules.txt")
    second = await make_document(session, teacher, b"Library hours are nine to six.", "rules.txt")
    await asyncio.gather(ingest_document(first.id), ingest_document(second.id))
    live = (await session.execute(select(Document.id).where(Document.removed_at.is_(None)))).scalars().all()
    assert live == [second.id]
    assert (await session.execute(select(func.count()).select_from(Chunk))).scalar_one() == 1


async def test_a_failed_new_upload_does_not_replace_a_good_one_but_a_good_one_replaces_a_failed_one(session, teacher):
    good = await make_document(session, teacher, b"Library opens at nine.", "rules.txt")
    await ingest_document(good.id)
    bad = await make_document(session, teacher, b"\xff\xfe not utf8", "rules.txt")
    await ingest_document(bad.id)
    assert (await reload(session, good)).removed_at is None and (await reload(session, bad)).status == "failed"
    better = await make_document(session, teacher, b"Library opens at eight.", "rules.txt")
    await ingest_document(better.id)
    assert (await reload(session, bad)).removed_reason == "replaced" and (await reload(session, good)).removed_reason == "replaced"


async def test_unfinished_documents_are_picked_up_again_after_a_restart(session, teacher):
    waiting = await make_document(session, teacher, b"Hostel gates close at ten.", "hostel.txt")
    done = await make_document(session, teacher, b"Fees are due in January.", "fees.txt")
    await ingest_document(done.id)
    removed = await make_document(session, teacher, b"Old news.", "news.txt")
    await remove_document(session, removed, by=teacher, reason="removed")
    await session.commit()
    assert await ingest_unfinished() == 1
    assert (await reload(session, waiting)).status == "ready"
    assert (await reload(session, removed)).status == "processing"


async def test_the_app_resumes_unfinished_documents_when_it_starts(session, teacher):
    from app.main import app

    waiting = await make_document(session, teacher, b"Hostel gates close at ten.", "hostel.txt")
    async with app.router.lifespan_context(app):
        for _ in range(100):
            await asyncio.sleep(0.05)
            await session.refresh(waiting)
            if waiting.status != "processing":
                break
    assert waiting.status == "ready"
