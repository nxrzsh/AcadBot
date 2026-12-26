"""Turns a parsed student CSV into a plan: who is created, who is updated, what structure is new.

Nothing here writes. The same plan feeds the preview and (in the confirm step) the real import,
so the two can never disagree about what a file means.
"""
import asyncio
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Level, Role, Section, Student, User
from app.security import hash_temporary_password, validate_password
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


@dataclass
class ImportResult:
    created: int
    updated: int
    levels_created: int
    sections_created: int


def _new_user(row: CsvRow, password_hash: str) -> User:
    return User(
        login_id=row.student_id,
        name=row.name,
        role=Role.student.value,
        password_hash=password_hash,
        must_change_password=True,
    )


async def apply_plan(session: AsyncSession, plan: ImportPlan) -> ImportResult:
    """Writes the plan inside the caller's transaction. The caller commits, or rolls everything back."""
    # bcrypt is slow and releases the GIL, so hash in worker threads before touching the database.
    hashes = await asyncio.gather(
        *(asyncio.to_thread(hash_temporary_password, row.password) for row in plan.creates)
    )

    level_ids = {name.lower(): id_ for id_, name in (await session.execute(select(Level.id, Level.name))).all()}
    for name in plan.new_levels:
        level = Level(name=name)
        session.add(level)
        await session.flush()
        level_ids[name.lower()] = level.id

    section_ids = {
        (level.lower(), name.lower()): id_
        for id_, level, name in (
            await session.execute(
                select(Section.id, Level.name, Section.name).join(Level, Level.id == Section.level_id)
            )
        ).all()
    }
    for level_name, section_name in plan.new_sections:
        section = Section(level_id=level_ids[level_name.lower()], name=section_name)
        session.add(section)
        await session.flush()
        section_ids[(level_name.lower(), section_name.lower())] = section.id

    def section_of(row: CsvRow) -> int:
        return section_ids[(row.level.lower(), row.section.lower())]

    users = [_new_user(row, password_hash) for row, password_hash in zip(plan.creates, hashes, strict=True)]
    session.add_all(users)
    await session.flush()
    session.add_all(
        Student(user_id=user.id, section_id=section_of(row)) for user, row in zip(users, plan.creates, strict=True)
    )

    if plan.updates:
        ids = [user_id for _, user_id in plan.updates]
        people = {u.id: u for u in (await session.execute(select(User).where(User.id.in_(ids)))).scalars()}
        placements = {
            s.user_id: s for s in (await session.execute(select(Student).where(Student.user_id.in_(ids)))).scalars()
        }
        for row, user_id in plan.updates:
            people[user_id].name = row.name
            if user_id in placements:
                placements[user_id].section_id = section_of(row)
            else:
                session.add(Student(user_id=user_id, section_id=section_of(row)))
    await session.flush()
    return ImportResult(
        created=len(plan.creates),
        updated=len(plan.updates),
        levels_created=len(plan.new_levels),
        sections_created=len(plan.new_sections),
    )
