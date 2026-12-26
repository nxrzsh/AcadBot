"""Attendance upload rules shared by preview and confirm, so both always agree.

Raises HTTPException for permission and lookup problems; that keeps the two routes thin.
"""
import asyncio
from dataclasses import dataclass, field
from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance_file import AttendanceFileError, AttendanceRow, parse_attendance
from app.models import Assignment, Attendance, Level, Role, Section, Student, Subject, User
from app.student_csv import RowError

# A teacher ahead of UTC can already be on tomorrow's date, so one day of slack is allowed.
FUTURE_SLACK = timedelta(days=1)


@dataclass
class Target:
    section_id: int
    section_label: str
    subject_id: int
    subject_label: str


@dataclass
class AttendancePlan:
    target: Target
    as_of: date
    format: str
    total_rows: int
    accepted: list[tuple[AttendanceRow, int]] = field(default_factory=list)  # (row, student user id)
    errors: list[RowError] = field(default_factory=list)
    replacing: int = 0


async def load_target(session: AsyncSession, user: User, section_id: int, subject_id: int) -> Target:
    """Finds the section and subject and checks this user may upload attendance for the pair."""
    placed = (
        await session.execute(
            select(Level.name, Section.name)
            .join(Level, Level.id == Section.level_id)
            .where(Section.id == section_id)
        )
    ).first()
    if placed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such section")
    subject_name = (await session.execute(select(Subject.name).where(Subject.id == subject_id))).scalar_one_or_none()
    if subject_name is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such subject")
    if user.role != Role.admin.value:
        assigned = (
            await session.execute(
                select(Assignment.id).where(
                    Assignment.staff_id == user.id,
                    Assignment.section_id == section_id,
                    Assignment.subject_id == subject_id,
                )
            )
        ).first()
        if assigned is None:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail="You are not assigned to this subject in this section",
            )
    return Target(
        section_id=section_id,
        section_label=f"{placed[0]} / {placed[1]}",
        subject_id=subject_id,
        subject_label=subject_name,
    )


def check_as_of(as_of: date | None) -> date:
    today = date.today()
    if as_of is None:
        return today
    if as_of > today + FUTURE_SLACK:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The date cannot be in the future")
    return as_of


async def build_plan(
    session: AsyncSession, target: Target, as_of: date | None, data: bytes
) -> AttendancePlan:
    when = check_as_of(as_of)
    try:
        parsed = await asyncio.to_thread(parse_attendance, data)  # Excel parsing is CPU work
    except AttendanceFileError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None

    plan = AttendancePlan(
        target=target, as_of=when, format=parsed.format, total_rows=parsed.total_rows,
        errors=list(parsed.errors),
    )
    members = {
        login.lower(): user_id
        for user_id, login in (
            await session.execute(
                select(User.id, User.login_id)
                .join(Student, Student.user_id == User.id)
                .where(
                    Student.section_id == target.section_id,
                    func.lower(User.login_id).in_([r.student_id.lower() for r in parsed.rows]),
                )
            )
        ).all()
    }
    for row in parsed.rows:
        user_id = members.get(row.student_id.lower())
        if user_id is None:
            # One wording for "unknown" and "in another section", so a file cannot be used to probe.
            plan.errors.append(
                RowError(row.line, f"Student ID {row.student_id} is not a student of {target.section_label}")
            )
        else:
            plan.accepted.append((row, user_id))
    plan.errors.sort(key=lambda e: e.row)

    ids = [user_id for _, user_id in plan.accepted]
    if ids:
        plan.replacing = (
            await session.execute(
                select(func.count())
                .select_from(Attendance)
                .where(Attendance.subject_id == target.subject_id, Attendance.student_id.in_(ids))
            )
        ).scalar_one()
    return plan
