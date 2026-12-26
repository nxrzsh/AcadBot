"""Reads the student CSV. Pure: no database, no side effects.

File-level problems (wrong encoding, missing columns, too many rows) raise CsvFileError.
Row-level problems are collected so an admin sees every mistake in one pass.
"""
import csv
import io
import re
from dataclasses import dataclass, field

MAX_ROWS = 5000
MAX_BYTES = 2 * 1024 * 1024
REQUIRED_COLUMNS = ("student_id", "name", "level", "section", "password")
_LIMITS = {"student_id": 100, "name": 200, "level": 100, "section": 100}
_MUST_HAVE = ("student_id", "name", "level", "section")  # password may be blank for existing students


class CsvFileError(Exception):
    """The whole file is unusable; the message is shown to the admin."""


@dataclass
class CsvRow:
    line: int
    student_id: str
    name: str
    level: str
    section: str
    password: str


@dataclass
class RowError:
    row: int
    message: str


@dataclass
class ParsedCsv:
    rows: list[CsvRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    total_rows: int = 0  # non-blank data rows, valid or not


def _header_key(raw: str) -> str:
    return re.sub(r"[\s\-]+", "_", raw.strip().lower())


def detect_delimiter(header_line: str) -> str:
    return max((",", ";", "\t"), key=header_line.count)


def _has_control_character(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


def parse_students_csv(data: bytes) -> ParsedCsv:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CsvFileError(
            "The file is not UTF-8 text. In Excel use Save As, then CSV UTF-8."
        ) from None
    if not text.strip():
        raise CsvFileError("The file is empty.")

    first_line = next(line for line in text.splitlines() if line.strip())
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=detect_delimiter(first_line))

    header: list[str] | None = None
    for cells in reader:
        if any(c.strip() for c in cells):
            header = cells
            break
    if header is None:  # something is in the file, but every cell is blank (an empty sheet saved as CSV)
        raise CsvFileError("The file is empty.")
    columns = {_header_key(name): index for index, name in enumerate(header)}
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        found = ", ".join(h.strip() for h in header)
        raise CsvFileError(
            f"Missing column(s): {', '.join(missing)}. "
            f"The file has: {found}. Needed: {', '.join(REQUIRED_COLUMNS)}."
        )

    parsed = ParsedCsv()
    first_seen: dict[str, int] = {}
    for cells in reader:
        if not any(c.strip() for c in cells):
            continue
        parsed.total_rows += 1
        if parsed.total_rows > MAX_ROWS:
            raise CsvFileError(
                f"The file has more than {MAX_ROWS:,} rows. Split it into several files."
            )
        line = reader.line_num
        values = {
            name: (cells[columns[name]].strip() if columns[name] < len(cells) else "")
            for name in REQUIRED_COLUMNS
        }
        problem = _row_problem(values)
        if problem is None:
            key = values["student_id"].lower()
            if key in first_seen:
                problem = (
                    f"Student ID {values['student_id']} appears more than once "
                    f"(first on row {first_seen[key]})"
                )
            else:
                first_seen[key] = line
        if problem:
            parsed.errors.append(RowError(row=line, message=problem))
            continue
        parsed.rows.append(CsvRow(line=line, **values))
    if parsed.total_rows == 0:
        raise CsvFileError("The file has a header but no student rows.")
    return parsed


def _row_problem(values: dict[str, str]) -> str | None:
    for name in _MUST_HAVE:
        if not values[name]:
            return f"{name} is empty"
    for name, limit in _LIMITS.items():
        if len(values[name]) > limit:
            return f"{name} is longer than {limit} characters"
    for name, value in values.items():
        if _has_control_character(value):
            return f"{name} contains a control character"
    return None
