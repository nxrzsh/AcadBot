"""A student's own attendance, with every derived number computed here (never by the model).

One loader, used by the student's page now and by the chat prompt later.
"""
from datetime import date

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance_math import classes_can_miss, classes_needed, meets_threshold, percentage
from app.models import Attendance, Institute, Subject
from app.naming import natural_key
from app.section_view import load_section_view

DEFAULT_THRESHOLD = 75


class Standing(BaseModel):
    classes_held: int
    classes_attended: int
    percentage: float | None
    meets_threshold: bool | None
    classes_can_miss: int | None
    classes_needed: int | None


class SubjectAttendance(BaseModel):
    subject_id: int
    subject_name: str
    subject_code: str | None
    has_data: bool
    classes_held: int | None = None
    classes_attended: int | None = None
    percentage: float | None = None
    meets_threshold: bool | None = None
    classes_can_miss: int | None = None
    classes_needed: int | None = None
    as_of_date: date | None = None


class AttendanceView(BaseModel):
    threshold: int
    overall: Standing | None
    subjects: list[SubjectAttendance]


def standing(held: int, attended: int, threshold: int) -> Standing:
    return Standing(
        classes_held=held,
        classes_attended=attended,
        percentage=percentage(held, attended),
        meets_threshold=meets_threshold(held, attended, threshold),
        classes_can_miss=classes_can_miss(held, attended, threshold),
        classes_needed=classes_needed(held, attended, threshold),
    )


async def load_attendance_view(session: AsyncSession, student_id: int) -> AttendanceView:
    institute = await session.get(Institute, 1)
    threshold = institute.attendance_threshold if institute else DEFAULT_THRESHOLD

    records = (
        await session.execute(
            select(Attendance, Subject)
            .join(Subject, Subject.id == Attendance.subject_id)
            .where(Attendance.student_id == student_id)
        )
    ).all()
    subjects: dict[int, SubjectAttendance] = {}
    total_held = total_attended = 0
    for record, subject in records:
        numbers = standing(record.classes_held, record.classes_attended, threshold)
        subjects[subject.id] = SubjectAttendance(
            subject_id=subject.id,
            subject_name=subject.name,
            subject_code=subject.code,
            has_data=True,
            as_of_date=record.as_of_date,
            **numbers.model_dump(),
        )
        total_held += record.classes_held
        total_attended += record.classes_attended

    # Subjects the section is taught but nothing has been uploaded for yet still get a line.
    section = await load_section_view(session, student_id)
    for subject in section.subjects if section else []:
        subjects.setdefault(
            subject.id,
            SubjectAttendance(
                subject_id=subject.id, subject_name=subject.name, subject_code=subject.code, has_data=False
            ),
        )
    return AttendanceView(
        threshold=threshold,
        overall=standing(total_held, total_attended, threshold) if records else None,
        subjects=sorted(subjects.values(), key=lambda s: natural_key(s.subject_name)),
    )
