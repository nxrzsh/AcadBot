"""Where suggested questions and their stored answers live, and when they go away."""
import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.models import Document, SuggestedQuestion
from app.rag.ingest import remove_document
from tests.helpers import make_document, make_user

VECTOR = [0.01] * 384


def suggestion(document_id, ordinal=0, **kw):
    fields = dict(
        document_id=document_id,
        ordinal=ordinal,
        question="When is the library open?",
        answer="It is open from nine to six. [1]",
        sources=[{"n": 1, "title": "Library rules", "page": 1}],
        embedding=VECTOR,
        embedding_model="test-model",
    )
    return SuggestedQuestion(**{**fields, **kw})


@pytest.fixture
async def doc(session):
    teacher = await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")
    return teacher, await make_document(session, teacher, b"The library opens at nine.", "library.txt")


async def test_a_suggestion_is_stored_with_its_answer_and_sources(session, doc):
    _, document = doc
    session.add(suggestion(document.id))
    await session.commit()
    row = (await session.execute(select(SuggestedQuestion))).scalar_one()
    assert row.question == "When is the library open?"
    assert row.answer.endswith("[1]")
    assert row.sources == [{"n": 1, "title": "Library rules", "page": 1}]
    assert row.created_at is not None


async def test_two_suggestions_cannot_share_a_position_in_one_document(session, doc):
    _, document = doc
    session.add_all([suggestion(document.id, 0), suggestion(document.id, 0, question="Another?")])
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


@pytest.mark.parametrize(
    "fields",
    [
        dict(question=""),
        dict(question="x" * 301),
        dict(answer=""),
        dict(answer="x" * 2001),
        dict(ordinal=-1),
        dict(embedding_model=""),
    ],
)
async def test_the_database_refuses_empty_or_oversized_text(session, doc, fields):
    _, document = doc
    session.add(suggestion(document.id, **fields))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_deleting_the_document_row_deletes_its_suggestions(session, doc):
    _, document = doc
    session.add(suggestion(document.id))
    await session.commit()
    await session.execute(delete(Document).where(Document.id == document.id))
    await session.commit()
    assert (await session.execute(select(SuggestedQuestion))).first() is None


async def test_removing_a_document_takes_its_suggestions_out_at_once(session, doc):
    teacher, document = doc
    session.add_all([suggestion(document.id, 0), suggestion(document.id, 1, question="Who runs it?")])
    await session.commit()
    await remove_document(session, document, by=teacher, reason="removed")
    await session.commit()
    assert (await session.execute(select(SuggestedQuestion))).first() is None
