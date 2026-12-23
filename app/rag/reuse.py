"""Finds a stored answer for a student's question, so the AI provider need not be called.

When a document was read, the provider wrote some questions and answers from it (app.rag.suggest).
A student's question that is the same as one of those, or close enough in meaning, gets that stored
answer back. "Close enough" is a cosine similarity of at least SUGGESTION_REUSE_MIN_SIMILARITY, a
setting above 1 turns this off.

The same rules as for search decide which stored answers a student may be given: the document must
be ready and not removed, and be institute-wide or for the student's own section. The question is
compared on its own, never joined to the one before it, because a stored answer is only right for
a question that stands alone. Stored with another embedding model, an answer is not compared.
"""
import asyncio
from dataclasses import dataclass

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Document, SuggestedQuestion
from app.rag.embedder import get_embedder

MAX_QUESTION_CHARS = 1000
MAX_OFFERED = 4  # suggested questions shown to a student at once


@dataclass(frozen=True)
class StoredAnswer:
    answer: str
    sources: list[dict]  # [{"n", "title", "page"}], the same shape chat messages keep
    similarity: float


async def find_stored_answer(session: AsyncSession, *, question: str, section_id: int | None) -> StoredAnswer | None:
    threshold = settings.SUGGESTION_REUSE_MIN_SIMILARITY
    text = " ".join(question.split())[:MAX_QUESTION_CHARS]
    if threshold > 1 or not text:
        return None
    embedder = get_embedder()
    vector = await asyncio.to_thread(embedder.embed_query, text)
    distance = SuggestedQuestion.embedding.cosine_distance(vector)
    row = (
        await session.execute(
            select(SuggestedQuestion.answer, SuggestedQuestion.sources, (1 - distance).label("similarity"))
            .join(Document, Document.id == SuggestedQuestion.document_id)
            .where(*_visible(section_id), SuggestedQuestion.embedding_model == embedder.model_name)
            .order_by(distance, SuggestedQuestion.id)
            .limit(1)
        )
    ).first()
    if row is None or row.similarity < threshold:
        return None
    return StoredAnswer(answer=row.answer, sources=list(row.sources), similarity=float(row.similarity))


def _visible(section_id: int | None):
    """The documents a student in this section may be given anything from (the same rule as search)."""
    return (
        Document.removed_at.is_(None),
        Document.status == "ready",
        or_(Document.scope == "institute", and_(Document.scope == "section", Document.section_id == section_id)),
    )


async def offered_questions(session: AsyncSession, *, section_id: int | None, limit: int = MAX_OFFERED) -> list[str]:
    """Up to `limit` stored questions to show a student. The first question of each document comes
    before the second of any, and the student's own section's documents come before institute-wide
    ones, so one long document cannot fill the list."""
    position = func.row_number().over(partition_by=SuggestedQuestion.document_id, order_by=SuggestedQuestion.ordinal)
    ranked = (
        select(
            SuggestedQuestion.question.label("question"),
            SuggestedQuestion.ordinal.label("ordinal"),
            position.label("position"),
            Document.id.label("document_id"),
            Document.scope.label("scope"),
            Document.created_at.label("created_at"),
        )
        .join(Document, Document.id == SuggestedQuestion.document_id)
        .where(*_visible(section_id))
        .subquery()
    )
    rows = await session.execute(
        select(ranked.c.question)
        .order_by(ranked.c.position, (ranked.c.scope == "section").desc(), ranked.c.created_at.desc(), ranked.c.document_id, ranked.c.ordinal)
        .limit(limit)
    )
    return list(rows.scalars())
