import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import Chunk, Document, Level, Section, Subject
from tests.helpers import make_user

VECTOR = [0.01] * 384


async def expect_integrity_error(session, *objects):
    session.add_all(objects)
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


@pytest.fixture
async def base(session):
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    section = Section(level_id=level.id, name="A")
    subject = Subject(name="Maths")
    session.add_all([section, subject])
    await session.commit()
    teacher = await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")
    # Plain ids, not ORM objects: a rollback expires objects, and reading them afterwards fails.
    return {"section_id": section.id, "subject_id": subject.id, "teacher_id": teacher.id}


def document(base, **kw):
    fields = dict(
        scope="institute",
        title="Library rules",
        file_name="library.pdf",
        file_format="pdf",
        file_size=1000,
        content=b"%PDF-1.4",
        uploaded_by=base["teacher_id"],
        uploader_name="Dr Rao",
        uploader_title="Lecturer",
    )
    return Document(**{**fields, **kw})


def chunk(doc_id, ordinal=0, **kw):
    fields = dict(
        document_id=doc_id,
        ordinal=ordinal,
        page=1,
        text="The library is open from nine to six.",
        embedding=VECTOR,
        embedding_model="test-model",
    )
    return Chunk(**{**fields, **kw})


async def test_new_document_starts_processing_and_live(session, base):
    doc = document(base)
    session.add(doc)
    await session.commit()
    assert (doc.status, doc.chunk_count, doc.removed_at, doc.created_at is not None) == ("processing", 0, None, True)


async def test_scope_and_section_must_agree(session, base):
    section_id, subject_id = base["section_id"], base["subject_id"]
    await expect_integrity_error(session, document(base, scope="section"))  # section scope needs a section
    await expect_integrity_error(session, document(base, scope="institute", section_id=section_id))
    await expect_integrity_error(session, document(base, scope="institute", subject_id=subject_id))
    await expect_integrity_error(session, document(base, scope="class"))  # unknown scope
    session.add(document(base, scope="section", section_id=section_id, subject_id=subject_id))
    await session.commit()


@pytest.mark.parametrize(
    "bad",
    [
        {"file_format": "exe"},
        {"status": "done"},
        {"title": ""},
        {"file_size": -1},
        {"file_size": 10 * 1024 * 1024 + 1},
        {"removed_at": "now"},  # a removal needs a reason
    ],
)
async def test_bad_document_values_are_refused(session, base, bad):
    if bad.get("removed_at"):
        from datetime import datetime, timezone

        bad = {"removed_at": datetime.now(timezone.utc)}
    await expect_integrity_error(session, document(base, **bad))


async def test_chunk_stores_a_vector_and_a_search_column(session, base):
    doc = document(base)
    session.add(doc)
    await session.commit()
    session.add(chunk(doc.id))
    await session.commit()
    row = (await session.execute(select(Chunk))).scalar_one()
    assert len(row.embedding) == 384 and row.embedding_model == "test-model"
    hit = await session.execute(text("SELECT count(*) FROM chunks WHERE tsv @@ websearch_to_tsquery('english', 'library open')"))
    assert hit.scalar_one() == 1


async def test_vector_search_orders_by_cosine_distance(session, base):
    doc = document(base)
    session.add(doc)
    await session.commit()
    near, far = [1.0] + [0.0] * 383, [0.0] * 383 + [1.0]
    session.add_all([chunk(doc.id, 0, text="near", embedding=near), chunk(doc.id, 1, text="far", embedding=far)])
    await session.commit()
    ordered = await session.execute(select(Chunk.text).order_by(Chunk.embedding.cosine_distance(near)))
    assert [r[0] for r in ordered] == ["near", "far"]


async def test_wrong_size_vector_and_duplicate_position_are_refused(session, base):
    doc = document(base)
    session.add(doc)
    await session.commit()
    doc_id = doc.id
    session.add(chunk(doc_id, embedding=[0.1, 0.2, 0.3]))
    with pytest.raises(DBAPIError):
        await session.commit()
    await session.rollback()
    session.add(chunk(doc_id, 0))
    await session.commit()
    await expect_integrity_error(session, chunk(doc_id, 0))
    await expect_integrity_error(session, chunk(doc_id, 1, text=""))


async def test_removing_things_cascades_the_right_way(session, base):
    section_doc = document(base, scope="section", section_id=base["section_id"], subject_id=base["subject_id"])
    inst_doc = document(base, file_name="rules.pdf")
    session.add_all([section_doc, inst_doc])
    await session.commit()
    session.add_all([chunk(section_doc.id), chunk(inst_doc.id)])
    await session.commit()

    await session.execute(delete(Subject).where(Subject.id == base["subject_id"]))
    await session.commit()
    await session.refresh(section_doc)
    assert section_doc.subject_id is None  # the label goes, the document stays

    await session.execute(text("DELETE FROM users WHERE id = :i"), {"i": base["teacher_id"]})
    await session.commit()
    await session.refresh(inst_doc)
    assert inst_doc.uploaded_by is None and inst_doc.uploader_name == "Dr Rao"  # the audit text stays

    await session.execute(delete(Section).where(Section.id == base["section_id"]))
    await session.commit()
    remaining = (await session.execute(select(Document.file_name))).scalars().all()
    assert remaining == ["rules.pdf"]  # the section's document went with it
    assert (await session.execute(select(Chunk))).scalars().all().__len__() == 1  # and its chunk too
