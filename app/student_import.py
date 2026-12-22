"""Turns a parsed student CSV into a plan: who is created, who is updated, what structure is new.

Nothing here writes. The same plan feeds the preview and (in the confirm step) the real import,
so the two can never disagree about what a file means.
"""
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Level, Role, Section, User
from app.security import validate_password
from app.student_csv import CsvRow, RowError, parse_students_csv


@dataclass
class ImportPlan:
    total_rows: int
    creates: list[CsvRow] = field(default_factory=list)
    updates: list[tuple[CsvRow, int]] = field(default_factory=list)  # (row, existing user id)
    new_levels: list[str] = field(default_factory=list)  # spelling taken from the file
    new_sections: list[tuple[str, str]] = field(default_factory=list)  # (level name, section name)
    errors: list[RowError] = field(default_factory=list)


async def build_plan(session: AsyncSession, data: bytes) -> ImportPlan:
    """Raises CsvFileError when the file as a whole is unusable."""
    parsed = parse_students_csv(data)
    plan = ImportPlan(total_rows=parsed.total_rows, errors=list(parsed.errors))

    wanted = [row.student_id.lower() for row in parsed.rows]
    found = {
        login.lower(): (user_id, role)
        for user_id, login, role in (
            await session.execute(
                select(User.id, User.login_id, User.role).where(func.lower(User.login_id).in_(wanted))
            )
        ).all()
    }

    valid: list[CsvRow] = []
    for row in parsed.rows:
        known = found.get(row.student_id.lower())
        if known is not None:
            user_id, role = known
            if role != Role.student.value:
                plan.errors.append(
                    RowError(row.line, f"Student ID {row.student_id} belongs to a staff or admin account")
                )
                continue
            plan.updates.append((row, user_id))  # existing student: their password is left alone
        else:
            problem = _new_student_password_problem(row.password)
            if problem:
                plan.errors.append(RowError(row.line, problem))
                continue
            plan.creates.append(row)
        valid.append(row)

    await _plan_structure(session, plan, valid)
    plan.errors.sort(key=lambda e: e.row)
    return plan


def _new_student_password_problem(password: str) -> str | None:
    if not password:
        return "password is required for a new student"
    try:
        validate_password(password)
    except ValueError as exc:
        return str(exc).rstrip(".")
    return None


async def _plan_structure(session: AsyncSession, plan: ImportPlan, rows: list[CsvRow]) -> None:
    levels = {name.lower() for (name,) in (await session.execute(select(Level.name))).all()}
    sections = {
        (level.lower(), section.lower())
        for level, section in (
            await session.execute(select(Level.name, Section.name).join(Level, Level.id == Section.level_id))
        ).all()
    }
    seen_levels: set[str] = set()
    seen_sections: set[tuple[str, str]] = set()
    for row in rows:
        level_key = row.level.lower()
        if level_key not in levels and level_key not in seen_levels:
            seen_levels.add(level_key)
            plan.new_levels.append(row.level)
        section_key = (level_key, row.section.lower())
        if section_key not in sections and section_key not in seen_sections:
            seen_sections.add(section_key)
            plan.new_sections.append((row.level, row.section))
