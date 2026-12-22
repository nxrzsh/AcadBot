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
# A student could tell the AI to answer with the marker and so put their own words on the staff's
# list. At most this many different questions are kept for one day and place; further new ones are
# dropped, while a question already on the list is still counted.
MAX_DISTINCT_PER_DAY = 100

_UPSERT = text(
    """
    INSERT INTO unanswered_questions (asked_on, section_id, question)
    VALUES (:day, :section_id, :question)
    ON CONFLICT (asked_on, (COALESCE(section_id, 0)),
                 (md5(lower(btrim(regexp_replace(question, '\\s+', ' ', 'g'))))))
    DO UPDATE SET times_asked = unanswered_questions.times_asked + 1
    """
)


_SAME_PLACE = "asked_on = :day AND COALESCE(section_id, 0) = COALESCE(:section_id, 0)"
_SAME_QUESTION = "md5(lower(btrim(regexp_replace(question, '\\s+', ' ', 'g')))) = md5(lower(btrim(regexp_replace(:question, '\\s+', ' ', 'g'))))"
_COUNT = text(f"SELECT count(*) FROM unanswered_questions WHERE {_SAME_PLACE}")
_COUNT_ONLY = text(f"UPDATE unanswered_questions SET times_asked = times_asked + 1 WHERE {_SAME_PLACE} AND {_SAME_QUESTION}")


async def record_unanswered(session: AsyncSession, section_id: int | None, question: str) -> None:
    """Adds the question (or counts it again). The caller commits."""
    if section_id is not None:
        members = (await session.execute(select(func.count()).select_from(Student).where(Student.section_id == section_id))).scalar_one()
        if members < MIN_GROUP:
            section_id = None
    day = datetime.now(timezone.utc).date()
    params = {"day": day, "section_id": section_id, "question": question.strip()}
    kept = (await session.execute(_COUNT, params)).scalar_one()
    await session.execute(_UPSERT if kept < MAX_DISTINCT_PER_DAY else _COUNT_ONLY, params)
