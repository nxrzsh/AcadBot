"""Recording the questions the assistant could not answer, without recording who asked.

record_unanswered is given the section and the question and nothing else: it never learns the
student, so it cannot store them. The section is kept only if at least MIN_GROUP students are in
it, so a teacher reading "Class 10 / A asked about the gym" cannot narrow it to one person.
"""
from datetime import datetime, timezone

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Student

MIN_GROUP = 5

_UPSERT = text(
    """
    INSERT INTO unanswered_questions (asked_on, section_id, question)
    VALUES (:day, :section_id, :question)
    ON CONFLICT (asked_on, (COALESCE(section_id, 0)),
                 (md5(lower(btrim(regexp_replace(question, '\\s+', ' ', 'g'))))))
    DO UPDATE SET times_asked = unanswered_questions.times_asked + 1
    """
)


async def record_unanswered(session: AsyncSession, section_id: int | None, question: str) -> None:
    """Adds the question (or counts it again). The caller commits."""
    if section_id is not None:
        members = (await session.execute(select(func.count()).select_from(Student).where(Student.section_id == section_id))).scalar_one()
        if members < MIN_GROUP:
            section_id = None
    day = datetime.now(timezone.utc).date()
    await session.execute(_UPSERT, {"day": day, "section_id": section_id, "question": question.strip()})
