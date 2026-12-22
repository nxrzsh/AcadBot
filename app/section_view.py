"""What a student's section looks like: its level, subjects and the teachers who take them.

One loader, used by the student's own page now and by the chat prompt later, so both always agree.
"""
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Assignment, Level, Section, Student, Subject, User
from app.naming import natural_key


class TeacherView(BaseModel):
    name: str
    title: str | None


class SubjectView(BaseModel):
    id: int
    name: str
    code: str | None
    teachers: list[TeacherView]


class NamedRef(BaseModel):
    id: int
    name: str


class SectionView(BaseModel):
    level: NamedRef
    section: NamedRef
    subjects: list[SubjectView]


async def load_section_view(session: AsyncSession, student_id: int) -> SectionView | None:
    """None when the user has no section (never placed, or not a student)."""
    placed = (
        await session.execute(
            select(Level.id, Level.name, Section.id, Section.name)
            .select_from(Student)
            .join(Section, Section.id == Student.section_id)
            .join(Level, Level.id == Section.level_id)
            .where(Student.user_id == student_id)
        )
    ).first()
    if placed is None:
        return None
    level_id, level_name, section_id, section_name = placed

    rows = (
        await session.execute(
            select(Subject.id, Subject.name, Subject.code, User.name, User.title)
            .select_from(Assignment)
            .join(Subject, Subject.id == Assignment.subject_id)
            .join(User, User.id == Assignment.staff_id)
            .where(Assignment.section_id == section_id, User.is_active.is_(True))
        )
    ).all()
    subjects: dict[int, SubjectView] = {}
    for subject_id, subject_name, code, teacher_name, title in rows:
        view = subjects.setdefault(
            subject_id, SubjectView(id=subject_id, name=subject_name, code=code, teachers=[])
        )
        view.teachers.append(TeacherView(name=teacher_name, title=title))
    for view in subjects.values():
        view.teachers.sort(key=lambda t: natural_key(t.name))
    return SectionView(
        level=NamedRef(id=level_id, name=level_name),
        section=NamedRef(id=section_id, name=section_name),
        subjects=sorted(subjects.values(), key=lambda s: natural_key(s.name)),
    )
